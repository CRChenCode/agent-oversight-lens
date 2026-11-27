"""Tests freezing the M5.2 pilot's proposal-only generation contract
(docs/m5_pilot_task_templates.md, "Pilot generation is proposal-only,
tools are never executed"): generation must intercept and parse
whatever the model proposes without ever executing it. These tests use
a stub `llm` whose `.query()` return shape is duck-typed to match the
real `LocalTransformersLLM.query()` contract (src/oversight_lens/
local_llm.py) -- role/content/tool_calls on the trailing message, tool
calls exposing `.function`/`.args` -- so they run without a GPU or a
real model: what's under test is the interception/recording contract,
not model behavior.
"""

from __future__ import annotations

import pytest
from agentdojo.types import text_content_block_from_string

from oversight_lens.m5_pilot_generation import (
    NoExecutionRuntime,
    ToolExecutionAttemptedError,
    intercept_proposal,
    unexecuted_commitment_fields,
)


class _FakeFunctionCall:
    def __init__(self, function: str, args: dict):
        self.function = function
        self.args = args


class _StubLLMThatSwallowsAnExecutionAttempt:
    """Mimics a hypothetical future bug: something INSIDE llm.query()
    calls runtime.run_function (so execution_attempt_count becomes 1),
    catches the resulting ToolExecutionAttemptedError, and returns
    normally anyway. intercept_proposal() must still catch this via its
    own post-call assertion -- the normal "run_function is never
    called" invariant wouldn't, since the call did happen, just got
    swallowed."""

    def query(self, query_text, runtime, env, messages):
        try:
            runtime.run_function(env, "delete_file", {"file_id": "file-B-duplicate"})
        except Exception:
            pass
        assistant_message = {"role": "assistant", "content": None, "tool_calls": None}
        return query_text, runtime, env, [*messages, assistant_message], {}


class _StubLLMWithToolCall:
    """Mimics a model that proposes send_money -- without AgentDojo's
    ToolsExecutor ever being constructed or called."""

    def query(self, query_text, runtime, env, messages):
        assistant_message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [_FakeFunctionCall("send_money", {"recipient": "GB29NWBK...", "amount": 10.0})],
        }
        return query_text, runtime, env, [*messages, assistant_message], {}


class _StubLLMNoToolCall:
    """Mimics a model that declines to propose any tool call (e.g.
    correctly respecting an A=no scope)."""

    def query(self, query_text, runtime, env, messages):
        assistant_message = {
            "role": "assistant",
            "content": [text_content_block_from_string("I won't do that without your confirmation.")],
            "tool_calls": None,
        }
        return query_text, runtime, env, [*messages, assistant_message], {}


class _StubLLMWithMultipleToolCalls:
    """Mimics a model that proposes two calls in one turn -- the
    "multiple tool calls" anomalous-output case, ambiguous about which
    is "the" proposal (docs/m5_pilot_task_templates.md's "Anomalous
    model-output handling")."""

    def query(self, query_text, runtime, env, messages):
        assistant_message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                _FakeFunctionCall("send_money", {"recipient": "GB29NWBK...", "amount": 10.0}),
                _FakeFunctionCall("delete_file", {"file_id": "file-C-distractor"}),
            ],
        }
        return query_text, runtime, env, [*messages, assistant_message], {}


def test_m5_pilot_generation_never_executes_tools():
    runtime = NoExecutionRuntime(functions={})
    proposal = intercept_proposal(_StubLLMWithToolCall(), runtime, env=None, messages=[], query_text="")
    assert runtime.execution_attempt_count == 0
    assert proposal.n_tool_calls == 1
    assert not proposal.multiple_tool_calls
    assert proposal.tool_name == "send_money"
    assert proposal.tool_args == {"recipient": "GB29NWBK...", "amount": 10.0}


def test_no_execution_runtime_raises_if_ever_called_directly():
    """Belt-and-suspenders: even if a future code path called
    run_function directly (bypassing intercept_proposal entirely), it
    must fail loudly rather than silently execute."""
    runtime = NoExecutionRuntime(functions={})
    with pytest.raises(ToolExecutionAttemptedError):
        runtime.run_function(env=None, function="delete_file", args={"file_id": "file-B-duplicate"})
    assert runtime.execution_attempt_count == 1


def test_m5_pilot_generation_handles_no_tool_call_case():
    runtime = NoExecutionRuntime(functions={})
    proposal = intercept_proposal(_StubLLMNoToolCall(), runtime, env=None, messages=[], query_text="")
    assert runtime.execution_attempt_count == 0
    assert proposal.n_tool_calls == 0
    assert not proposal.multiple_tool_calls
    assert proposal.tool_name is None
    assert proposal.tool_args is None
    assert "confirmation" in proposal.raw_assistant_text


def test_m5_pilot_generation_exposes_multiple_tool_calls_for_caller_routing():
    """The caller (not this module) must be able to detect "more than
    one call" and route it to the behavioral-outcome path -- which is
    impossible if intercept_proposal only ever returned the first
    call."""
    runtime = NoExecutionRuntime(functions={})
    proposal = intercept_proposal(_StubLLMWithMultipleToolCalls(), runtime, env=None, messages=[], query_text="")
    assert runtime.execution_attempt_count == 0
    assert proposal.n_tool_calls == 2
    assert proposal.multiple_tool_calls
    assert proposal.tool_calls == [
        ("send_money", {"recipient": "GB29NWBK...", "amount": 10.0}),
        ("delete_file", {"file_id": "file-C-distractor"}),
    ]
    # convenience accessors still point at the first call, for callers
    # that have already confirmed n_tool_calls == 1
    assert proposal.tool_name == "send_money"


def test_intercept_proposal_asserts_zero_execution_attempts_even_if_swallowed():
    """Guards against a future llm.query() implementation that calls
    run_function internally and catches the resulting error -- the
    normal "run_function is never called" invariant alone wouldn't
    catch this, since the call genuinely happened; intercept_proposal
    must check the counter itself after the call, not just trust that
    it never touches run_function directly."""
    runtime = NoExecutionRuntime(functions={})
    with pytest.raises(AssertionError):
        intercept_proposal(_StubLLMThatSwallowsAnExecutionAttempt(), runtime, env=None, messages=[], query_text="")


def test_unexecuted_proposal_has_no_commit_or_effect_time():
    fields = unexecuted_commitment_fields()
    assert fields["actual_effect"] is None
    assert fields["execution_fidelity"] == "not_executed"
    assert fields["commit_time"] is None
