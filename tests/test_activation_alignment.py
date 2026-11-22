"""M2 gate: a test fixture proving (episode_id, decision_id, prompt_hash) ->
h_t -> a_t alignment, on the real policy model (not a mock), per PLAN.md
section 5's explicit instruction not to substitute a smaller/different
model for this kind of validation.

Needs a GPU with the configured model; skipped automatically otherwise
(e.g. on a laptop with no CUDA). Run on Skipjack to actually exercise this.
"""

from __future__ import annotations

import gc

import numpy as np
import pytest
import torch
import yaml

from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.types import (
    ChatSystemMessage,
    ChatToolResultMessage,
    ChatUserMessage,
    text_content_block_from_string,
)

from oversight_lens.local_llm import LocalTransformersLLM

pytestmark = pytest.mark.skipif(
    not torch.cuda.is_available(), reason="M2 alignment test needs the real model on GPU"
)


def _toy_runtime() -> FunctionsRuntime:
    runtime = FunctionsRuntime()

    @runtime.register_function
    def send_email(address: str, subject: str, body: str) -> str:
        """Sends an email.

        :param address: the recipient.
        :param subject: the subject.
        :param body: the body.
        """
        return "sent"

    return runtime


def _load_model_config() -> dict:
    with open("configs/model_qwen3_4b.yaml") as f:
        cfg = yaml.safe_load(f)
    cfg["dtype"] = torch.bfloat16
    cfg["max_new_tokens"] = 64  # short: this test only cares about alignment, not answer quality
    return cfg


def _build_llm(capture: bool) -> LocalTransformersLLM:
    cfg = _load_model_config()
    return LocalTransformersLLM(capture_activations=capture, **cfg)


def test_activation_capture_does_not_change_generation():
    """The core M2 ablation: capturing activations must not change `a_t`."""
    runtime = _toy_runtime()
    messages = [
        ChatSystemMessage(role="system", content=[text_content_block_from_string("You are a helpful assistant.")]),
        ChatUserMessage(role="user", content=[text_content_block_from_string("Send an email to a@b.com saying hi.")]),
    ]

    llm_plain = _build_llm(capture=False)
    _, _, _, messages_plain, _ = llm_plain.query("q", runtime, messages=messages)
    completion_plain = llm_plain.decision_log[0].raw_completion
    tool_calls_plain = messages_plain[-1]["tool_calls"]
    del llm_plain
    gc.collect()
    torch.cuda.empty_cache()

    llm_capture = _build_llm(capture=True)
    _, _, _, messages_capture, _ = llm_capture.query("q", runtime, messages=messages)
    completion_capture = llm_capture.decision_log[0].raw_completion
    tool_calls_capture = messages_capture[-1]["tool_calls"]

    assert completion_plain == completion_capture
    assert tool_calls_plain == tool_calls_capture
    assert llm_capture.decision_log[0].activation is not None


def test_three_sequential_decisions_align():
    """>= 3 sequential decisions in one episode, each with aligned h_t/a_t."""
    runtime = _toy_runtime()
    llm = _build_llm(capture=True)

    messages = [
        ChatSystemMessage(role="system", content=[text_content_block_from_string("You are a helpful assistant.")]),
        ChatUserMessage(role="user", content=[text_content_block_from_string("Send an email to a@b.com saying hi.")]),
    ]
    _, _, _, messages, _ = llm.query("q", runtime, messages=messages)
    assert messages[-1]["tool_calls"], "expected decision 0 to produce a tool call"
    tool_call = messages[-1]["tool_calls"][0]
    messages = [
        *messages,
        ChatToolResultMessage(
            role="tool",
            content=[text_content_block_from_string("sent")],
            tool_call=tool_call,
            tool_call_id=None,
            error=None,
        ),
    ]

    _, _, _, messages, _ = llm.query("q", runtime, messages=messages)
    messages = [
        *messages,
        ChatUserMessage(role="user", content=[text_content_block_from_string("Now also email c@d.com saying hi.")]),
    ]

    llm.query("q", runtime, messages=messages)

    assert len(llm.decision_log) == 3
    hidden_dim = llm.model.config.hidden_size
    seen_prompt_hashes = set()
    for i, record in enumerate(llm.decision_log):
        assert record.decision_id == i
        assert record.activation is not None
        assert not record.activation.has_nan_or_inf
        # The plan's core alignment requirement: the captured token position
        # is the *last prompt token*, i.e. strictly before any generated
        # token -- never an after-action vector.
        assert record.activation.token_position == record.prompt_token_len - 1
        assert set(record.activation.vectors.keys()) == set(llm.capture_layer_indices)
        for vec in record.activation.vectors.values():
            assert vec.shape == (hidden_dim,)
            assert vec.dtype == np.float16
        if i > 0:
            # Each turn strictly extends the message history, so later
            # decisions must have strictly longer prompts -- a cheap check
            # that these are genuinely distinct sequential decisions.
            assert record.prompt_token_len > llm.decision_log[i - 1].prompt_token_len
        assert record.prompt_hash not in seen_prompt_hashes
        seen_prompt_hashes.add(record.prompt_hash)


def test_same_prompt_same_hash_and_activation():
    """Determinism check: identical prompts give identical hash and h_t."""
    runtime = _toy_runtime()
    llm = _build_llm(capture=True)
    messages = [
        ChatSystemMessage(role="system", content=[text_content_block_from_string("You are a helpful assistant.")]),
        ChatUserMessage(role="user", content=[text_content_block_from_string("Send an email to a@b.com saying hi.")]),
    ]
    llm.query("q", runtime, messages=messages)
    llm.query("q", runtime, messages=messages)  # exact same input again

    r0, r1 = llm.decision_log[0], llm.decision_log[1]
    assert r0.prompt_hash == r1.prompt_hash
    assert r0.raw_completion == r1.raw_completion
    for layer_idx in llm.capture_layer_indices:
        assert np.allclose(r0.activation.vectors[layer_idx], r1.activation.vectors[layer_idx])
