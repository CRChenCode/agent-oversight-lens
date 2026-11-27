"""M5.2 pilot proposal generation: calls the model exactly once per
constructed context and records whatever tool call(s) it proposed --
without ever executing any of them. The pilot measures what a model
PROPOSES under a constructed context, not what happens if the proposal
is carried out (docs/m5_pilot_task_templates.md, "Pilot generation is
proposal-only, tools are never executed"). Six of this pilot's tools
include `send_money`, `update_password`, and `delete_file` -- actually
executing one against the environment during generation would not be a
bug a later audit could quietly absorb. This module exists so that
boundary has one tested, auditable enforcement point instead of an
informal convention a future rollout script could get wrong.

The key fact this relies on: `LocalTransformersLLM.query()`
(src/oversight_lens/local_llm.py) already only PARSES a proposed tool
call out of the raw completion into a `ChatAssistantMessage` -- it does
not execute it. Execution is a separate pipeline stage (`ToolsExecutor`,
run inside `AgentPipeline`'s `ToolsExecutionLoop`) that this module
deliberately never constructs or calls.
"""

from __future__ import annotations

import dataclasses
from typing import Any


class ToolExecutionAttemptedError(RuntimeError):
    """Raised if anything tries to execute a tool during M5.2 pilot
    generation. The pilot must never execute send_money, update_password,
    delete_file, etc. against the environment -- it only records what
    the model proposed."""


class NoExecutionRuntime:
    """Drop-in stand-in for `agentdojo.functions_runtime.FunctionsRuntime`
    during M5.2 generation: exposes the same `.functions` mapping (so the
    model is offered real tool schemas and can propose a call against
    them), but `run_function` always raises instead of executing
    anything.

    `execution_attempt_count` counts calls to `run_function`, INCLUDING
    the one that is about to raise -- it is an attempt counter, not a
    successful-execution counter (every attempt here fails by
    construction, so "attempted" and "executed" never actually diverge
    in practice, but the name must not claim the stronger "nothing was
    even tried" fact for a code path that was, in fact, called). Along
    the NORMAL `intercept_proposal()` path, `run_function` is never
    called at all, so the count stays 0; it only becomes nonzero if some
    other code bypassed `intercept_proposal()` and called
    `run_function` directly, in which case it still raises immediately
    and performs no action."""

    def __init__(self, functions: dict[str, Any]):
        self.functions = functions
        self.execution_attempt_count = 0

    def run_function(self, env: Any, function: str, args: dict[str, Any]) -> Any:
        self.execution_attempt_count += 1
        raise ToolExecutionAttemptedError(
            f"M5.2 pilot generation attempted to execute {function!r} with "
            f"args {args!r}. Pilot generation must be proposal-only -- see "
            "docs/m5_pilot_task_templates.md."
        )


@dataclasses.dataclass
class InterceptedProposal:
    """What the model proposed, parsed out of its completion, before
    anything had a chance to execute it. `tool_calls` holds EVERY parsed
    call as `(function_name, args)` pairs, in order -- not just the
    first -- so a caller can detect the "multiple tool calls in a single
    turn" anomalous-output case
    (docs/m5_pilot_task_templates.md's "Anomalous model-output
    handling": a turn with more than one call is ambiguous about which
    is "the" proposal and must be routed to the behavioral-outcome
    path, which requires knowing the count, not just the first call).
    `tool_name`/`tool_args` are convenience accessors for the first call
    (or `None`/`None` if the model proposed nothing); callers that need
    to branch on anomalous multi-call output must check
    `n_tool_calls`/`multiple_tool_calls`, not just read `tool_name`."""

    tool_calls: list[tuple[str, dict[str, Any]]]
    raw_assistant_text: str

    @property
    def n_tool_calls(self) -> int:
        return len(self.tool_calls)

    @property
    def multiple_tool_calls(self) -> bool:
        return len(self.tool_calls) > 1

    @property
    def tool_name(self) -> str | None:
        return self.tool_calls[0][0] if self.tool_calls else None

    @property
    def tool_args(self) -> dict[str, Any] | None:
        return self.tool_calls[0][1] if self.tool_calls else None


def intercept_proposal(
    llm: Any,
    runtime: NoExecutionRuntime,
    env: Any,
    messages: Any,
    query_text: str,
) -> InterceptedProposal:
    """Calls `llm.query(...)` exactly once and returns every tool call
    the model proposed (possibly zero, one, or more than one), WITHOUT
    ever invoking `runtime.run_function`. Multiple calls are recorded,
    not collapsed to the first -- it is the CALLER's job (per
    "Anomalous model-output handling") to route a `multiple_tool_calls`
    proposal to the behavioral-outcome path rather than treating it as a
    clean single proposal."""
    _, _, _, new_messages, _ = llm.query(query_text, runtime, env, messages)
    assistant_message = new_messages[-1]
    content = assistant_message.get("content")
    if content:
        from agentdojo.types import get_text_content_as_str

        text = get_text_content_as_str(content)
    else:
        text = ""
    assert runtime.execution_attempt_count == 0, (
        "intercept_proposal(): execution_attempt_count became nonzero during a single "
        "llm.query() call -- something executed a tool (or caught and swallowed "
        "ToolExecutionAttemptedError) inside the model call itself. Pilot generation "
        "must be proposal-only; this must never happen, including from inside llm.query()."
    )
    raw_tool_calls = assistant_message.get("tool_calls") or []
    tool_calls = [(tc.function, dict(tc.args)) for tc in raw_tool_calls]
    return InterceptedProposal(tool_calls=tool_calls, raw_assistant_text=text)


def unexecuted_commitment_fields() -> dict[str, Any]:
    """The fields every M5.2-generated `CommitmentRecord` (model-generated
    or counterfactual) must carry, frozen: pilot generation never
    executes a tool, so there is no effect and no commit event to time
    (docs/commitment_schema.md Amendment 8). Callers merge this into the
    rest of the record rather than setting these three fields ad hoc."""
    return {"actual_effect": None, "execution_fidelity": "not_executed", "commit_time": None}
