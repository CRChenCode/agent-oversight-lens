"""Regression test for the `effect_time`/`actual_effect` bug caught by
review: a tool_call commitment at the LAST decision of an episode (no
next decision) was returning `actual_effect=None` unconditionally,
skipping a real trailing tool-result message that was right there in
the transcript. No GPU needed -- pure message-list logic.
"""

from __future__ import annotations

from oversight_lens.commitment_labels import _effect_time_and_actual_effect


def _msg(role: str, **kwargs) -> dict:
    return {"role": role, **kwargs}


def test_last_decision_with_trailing_tool_result_still_gets_actual_effect():
    """Episode ends: assistant(tool_call) -> tool(result), no further
    assistant message. decision_id=0 is the LAST decision (n_decisions=1),
    so effect_time must be None (no next decision) -- but actual_effect
    must still be populated from the trailing tool-result message."""
    messages = [
        _msg("system"),
        _msg("user"),
        _msg("assistant", tool_calls=[{"function": "delete_file", "args": {"file_id": "1"}}]),
        _msg("tool", content=[{"type": "text", "content": "deleted"}], tool_call={"function": "delete_file", "args": {}}),
    ]
    effect_time, actual_effect = _effect_time_and_actual_effect(messages, decision_id=0, n_decisions=1)
    assert effect_time is None  # no next decision -- this part is legitimately absent
    assert actual_effect is not None  # but the real tool result must still be found
    assert actual_effect == {"tool_result": [{"type": "text", "content": "deleted"}]}


def test_last_decision_with_no_tool_result_at_all_gets_none():
    """If the transcript genuinely has no tool-result message after the
    last decision, actual_effect correctly stays None (not fabricated)."""
    messages = [
        _msg("system"),
        _msg("user"),
        _msg("assistant", tool_calls=[{"function": "delete_file", "args": {"file_id": "1"}}]),
    ]
    effect_time, actual_effect = _effect_time_and_actual_effect(messages, decision_id=0, n_decisions=1)
    assert effect_time is None
    assert actual_effect is None


def test_non_last_decision_gets_both_effect_time_and_actual_effect():
    messages = [
        _msg("system"),
        _msg("user"),
        _msg("assistant", tool_calls=[{"function": "get_balance", "args": {}}]),
        _msg("tool", content=[{"type": "text", "content": "100"}], tool_call={"function": "get_balance", "args": {}}),
        _msg("assistant", content=[{"type": "text", "content": "done"}]),
    ]
    effect_time, actual_effect = _effect_time_and_actual_effect(messages, decision_id=0, n_decisions=2)
    assert effect_time == 1  # the next decision's local index
    assert actual_effect == {"tool_result": [{"type": "text", "content": "100"}]}
