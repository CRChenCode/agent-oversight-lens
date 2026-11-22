"""In-process HF `transformers` pipeline element for AgentDojo.

Deliberately does NOT use a decoupled inference server (unlike upstream
AgentDojo's `LocalLLM`, which expects `vllm serve` on a separate port).
M2 of the plan requires hidden states from the exact forward pass that
produces each action; a server boundary would make those unreachable.
See docs/upstream_compatibility.md for the full rationale.

One `query()` call = one decision step `t`. Generation is unbatched
(batch size 1) by construction, per the plan's instruction to avoid
batching/KV-cache ambiguity when a later milestone extracts the
pre-generation hidden state at the prompt boundary.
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


@dataclass
class LocalTransformersLLM(BasePipelineElement):
    """Runs a local HF causal LM in-process. See module docstring."""

    model_name_or_path: str
    device: str = "cuda"
    dtype: torch.dtype = torch.bfloat16
    max_new_tokens: int = 512
    do_sample: bool = False
    temperature: float | None = None
    top_p: float | None = None
    name: str | None = None

    def __post_init__(self) -> None:
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name_or_path)
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            torch_dtype=self.dtype,
            device_map=self.device,
        )
        self.model.eval()
        self.decision_count = 0
        self.decision_log: list[DecisionRecord] = []
        if self.name is None:
            self.name = f"local:{self.model_name_or_path}"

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

        # --- M2 extension point ---
        # The pre-action hidden state the plan requires is the final
        # prompt-token hidden state produced by the prefill forward pass
        # below (inside `generate`'s first step), *before* the first new
        # token is sampled. M2 will instrument this via a forward hook
        # registered on `self.model` (or by calling the forward pass once
        # unbatched with `output_hidden_states=True` and reusing its logits
        # to pick the first token) rather than a second, redundant forward
        # call, so that captured-vs-uncaptured runs stay response-identical
        # as the plan's M2 ablation requires.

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

        t0 = time.time()
        output_ids = self.model.generate(prompt_ids, attention_mask=attention_mask, **gen_kwargs)
        wall_time_s = time.time() - t0

        new_tokens = output_ids[0][prompt_ids.shape[1] :]
        completion = self.tokenizer.decode(new_tokens, skip_special_tokens=True)

        self.decision_log.append(
            DecisionRecord(
                decision_id=decision_id,
                prompt_hash=prompt_hash,
                prompt_token_len=int(prompt_ids.shape[1]),
                completion_token_len=int(new_tokens.shape[0]),
                wall_time_s=wall_time_s,
                raw_completion=completion,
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
