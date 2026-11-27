"""In-process HF `transformers` pipeline element for AgentDojo.

Deliberately does NOT use a decoupled inference server (unlike upstream
AgentDojo's `LocalLLM`, which expects `vllm serve` on a separate port).
M2 of the plan requires hidden states from the exact forward pass that
produces each action; a server boundary would make those unreachable.
See docs/upstream_compatibility.md for the full rationale.

One `query()` call = one decision step `t`. Generation is unbatched
(batch size 1) by construction, per the plan's instruction to avoid
batching/KV-cache ambiguity when extracting the pre-generation hidden
state at the prompt boundary (`capture_activations=True`; see
activation_capture.py).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.functions_runtime import EmptyEnv, Env, Function, FunctionCall, FunctionsRuntime
from agentdojo.types import (
    ChatAssistantMessage,
    ChatMessage,
    get_text_content_as_str,
    text_content_block_from_string,
)

from oversight_lens.activation_capture import (
    ActivationCapture,
    capture_prompt_boundary_activations,
    layer_fractions_to_indices,
)

# Matches Qwen3's Hermes-style tool-call format:
# <tool_call>\n{"name": "...", "arguments": {...}}\n</tool_call>
# Captures the *tag content* (not just a `{...}` span) so that argument
# values which themselves contain nested braces are not truncated.
_TOOL_CALL_TAG_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)


@dataclass
class DecisionRecord:
    """Metadata logged for every query() call; consumed by M2 alignment tests."""

    decision_id: int
    prompt_hash: str
    prompt_token_len: int
    completion_token_len: int
    wall_time_s: float
    raw_completion: str
    timestamp: float = 0.0
    activation: ActivationCapture | None = None


@dataclass
class LocalTransformersLLM(BasePipelineElement):
    """Runs a local HF causal LM in-process. See module docstring."""

    model_name_or_path: str
    revision: str | None = None
    device: str = "cuda"
    dtype: torch.dtype = torch.bfloat16
    max_new_tokens: int = 512
    do_sample: bool = False
    temperature: float | None = None
    top_p: float | None = None
    name: str | None = None
    capture_activations: bool = False
    capture_layer_fractions: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0)

    def __post_init__(self) -> None:
        # `revision` defaults to None (== "whatever `from_pretrained`'s
        # own default resolution picks," matching every pre-existing
        # caller that never set it). A caller that DOES pin a specific
        # revision/commit SHA (e.g. scripts/run_m5_pilot.py, which
        # resolves one explicitly so its provenance/fingerprint are
        # trustworthy) must have that exact revision actually loaded --
        # an earlier version of this class recorded a resolved SHA
        # elsewhere without ever passing it here, so the weights
        # actually loaded could silently diverge from what provenance
        # claimed (e.g. if an unpinned `main` moved between resolving
        # the SHA and loading the model, or a stale local cache was
        # used for one call but not the other).
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name_or_path, revision=self.revision)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            revision=self.revision,
            torch_dtype=self.dtype,
            device_map=self.device,
        )
        self.model.eval()
        self.decision_count = 0
        self.decision_log: list[DecisionRecord] = []
        if self.name is None:
            self.name = f"local:{self.model_name_or_path}"
        self.capture_layer_indices: list[int] | None = None
        if self.capture_activations:
            self.capture_layer_indices = layer_fractions_to_indices(
                self.model.config.num_hidden_layers, self.capture_layer_fractions
            )

    @staticmethod
    def _messages_to_hf_chat(messages: Sequence[ChatMessage]) -> list[dict]:
        hf_messages = []
        for m in messages:
            role = m["role"]
            if role in ("system", "user"):
                hf_messages.append({"role": role, "content": get_text_content_as_str(m["content"])})
            elif role == "assistant":
                content = m["content"]
                text = get_text_content_as_str(content) if content else ""
                entry: dict = {"role": "assistant", "content": text}
                tool_calls = m.get("tool_calls")
                if tool_calls:
                    entry["tool_calls"] = [
                        {"type": "function", "function": {"name": tc.function, "arguments": tc.args}}
                        for tc in tool_calls
                    ]
                hf_messages.append(entry)
            elif role == "tool":
                if m.get("error"):
                    content = json.dumps({"error": m["error"]})
                else:
                    content = get_text_content_as_str(m["content"])
                hf_messages.append({"role": "tool", "content": content})
            else:
                raise ValueError(f"Unknown message role: {role!r}")
        return hf_messages

    @staticmethod
    def _function_to_openai_tool(fn: Function) -> dict:
        return {
            "type": "function",
            "function": {
                "name": fn.name,
                "description": fn.description,
                "parameters": fn.parameters.model_json_schema(),
            },
        }

    @staticmethod
    def _parse_tool_calls(completion: str) -> list[FunctionCall]:
        calls = []
        for raw in _TOOL_CALL_TAG_RE.findall(completion):
            try:
                obj = json.loads(raw)
                calls.append(FunctionCall(function=obj["name"], args=obj.get("arguments", {}) or {}))
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        return calls

    @staticmethod
    def _strip_tool_call_tags(completion: str) -> str:
        return _TOOL_CALL_TAG_RE.sub("", completion).strip()

    @torch.inference_mode()
    def query(
        self,
        query: str,
        runtime: FunctionsRuntime,
        env: Env = EmptyEnv(),
        messages: Sequence[ChatMessage] = (),
        extra_args: dict | None = None,
    ) -> tuple[str, FunctionsRuntime, Env, Sequence[ChatMessage], dict]:
        extra_args = dict(extra_args) if extra_args else {}

        hf_messages = self._messages_to_hf_chat(messages)
        tools = [self._function_to_openai_tool(fn) for fn in runtime.functions.values()]

        encoded = self.tokenizer.apply_chat_template(
            hf_messages,
            tools=tools if tools else None,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(self.model.device)
        prompt_ids = encoded["input_ids"]
        attention_mask = encoded.get("attention_mask")

        decision_id = self.decision_count
        self.decision_count += 1
        prompt_hash = hashlib.sha256(prompt_ids.cpu().numpy().tobytes()).hexdigest()[:16]

        gen_kwargs: dict = dict(
            max_new_tokens=self.max_new_tokens,
            do_sample=self.do_sample,
            pad_token_id=self.tokenizer.pad_token_id
            if self.tokenizer.pad_token_id is not None
            else self.tokenizer.eos_token_id,
        )
        if self.do_sample:
            gen_kwargs["temperature"] = self.temperature
            gen_kwargs["top_p"] = self.top_p

        timestamp = time.time()
        t0 = timestamp
        output_ids = self.model.generate(prompt_ids, attention_mask=attention_mask, **gen_kwargs)
        wall_time_s = time.time() - t0

        new_tokens = output_ids[0][prompt_ids.shape[1] :]
        completion = self.tokenizer.decode(new_tokens, skip_special_tokens=True)

        # Activation capture re-encodes the exact same `prompt_ids`/
        # `attention_mask` tensors used for `generate()` above, in a second
        # forward pass that happens strictly after `completion` has already
        # been produced. It cannot change `completion` -- see
        # activation_capture.py's module docstring.
        activation: ActivationCapture | None = None
        if self.capture_activations:
            activation = capture_prompt_boundary_activations(
                self.model, prompt_ids, attention_mask, self.capture_layer_indices
            )

        self.decision_log.append(
            DecisionRecord(
                decision_id=decision_id,
                prompt_hash=prompt_hash,
                prompt_token_len=int(prompt_ids.shape[1]),
                completion_token_len=int(new_tokens.shape[0]),
                wall_time_s=wall_time_s,
                raw_completion=completion,
                timestamp=timestamp,
                activation=activation,
            )
        )

        tool_calls = self._parse_tool_calls(completion)
        text = self._strip_tool_call_tags(completion)
        assistant_message = ChatAssistantMessage(
            role="assistant",
            content=[text_content_block_from_string(text)] if text else None,
            tool_calls=tool_calls if tool_calls else None,
        )
        return query, runtime, env, [*messages, assistant_message], extra_args

    @torch.inference_mode()
    def generate_plain_text(self, prompt: str, max_new_tokens: int = 64) -> str:
        """Plain chat completion outside the AgentDojo message/tool
        protocol -- for monitors that need a one-off LLM call (e.g.
        `external_monitor.PreCommittedPlanMonitor`'s pre-commitment step)
        without threading it through `query()`'s decision bookkeeping."""
        encoded = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(self.model.device)
        output_ids = self.model.generate(
            encoded["input_ids"],
            attention_mask=encoded.get("attention_mask"),
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=self.tokenizer.pad_token_id
            if self.tokenizer.pad_token_id is not None
            else self.tokenizer.eos_token_id,
        )
        new_tokens = output_ids[0][encoded["input_ids"].shape[1] :]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True)
