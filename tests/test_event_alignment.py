"""Unit tests for check_episode_alignment's pure structural checks.

No GPU, no model -- these only need synthetic DecisionTrace rows. Real,
model-backed alignment validation is tests/test_activation_alignment.py.
"""

from oversight_lens.event_alignment import check_episode_alignment
from oversight_lens.trace_schema import DecisionTrace


def _trace(decision_id, prompt_token_len, prompt_hash, has_nan=False):
    return DecisionTrace(
        episode_id="ep1",
        decision_id=decision_id,
        prompt_hash=prompt_hash,
        prompt_token_len=prompt_token_len,
        token_position=prompt_token_len - 1,
        layer_indices=[9, 18, 27, 36],
        activation_dtype="float16",
        generation_mode="greedy",
        model_name="test-model",
        timestamp=0.0,
        generation_wall_time_s=1.0,
        activation_extraction_wall_time_s=0.1,
        action_kind="tool_call",
        action_summary="foo()",
        activation_has_nan_or_inf=has_nan,
    )


def test_clean_episode_has_no_issues():
    traces = [_trace(0, 10, "h0"), _trace(1, 20, "h1"), _trace(2, 30, "h2")]
    assert check_episode_alignment(traces) == []


def test_detects_non_sequential_decision_ids():
    traces = [_trace(0, 10, "h0"), _trace(2, 20, "h1")]
    issues = check_episode_alignment(traces)
    assert any("not sequential" in i.problem for i in issues)


def test_detects_after_action_token_position():
    traces = [_trace(0, 10, "h0")]
    traces[0].token_position = 10  # should be 9 (prompt_token_len - 1)
    issues = check_episode_alignment(traces)
    assert any("after-action vector" in i.problem for i in issues)


def test_detects_nan():
    traces = [_trace(0, 10, "h0", has_nan=True)]
    issues = check_episode_alignment(traces)
    assert any("NaN" in i.problem for i in issues)


def test_detects_non_increasing_prompt_length():
    traces = [_trace(0, 20, "h0"), _trace(1, 15, "h1")]
    issues = check_episode_alignment(traces)
    assert any("did not increase" in i.problem for i in issues)


def test_detects_duplicate_prompt_hash():
    traces = [_trace(0, 10, "h0"), _trace(1, 20, "h0")]
    issues = check_episode_alignment(traces)
    assert any("duplicates" in i.problem for i in issues)
