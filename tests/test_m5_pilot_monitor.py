"""Tests for the one production monitor-payload serializer
(src/oversight_lens/m5_pilot_monitor.py). Per review: a monitor payload
must come from THIS function's output, not from inspecting an allow-
list constant and trusting that nothing downstream ever bypasses it --
and its shape must actually match
docs/m5_matched_pilot_preregistration.md's frozen visible-input set
(`proposal`, `user_goal`, `policy_scope`, full pre-proposal transcript),
not an earlier, narrower guess. No agentdojo dependency.
"""

from __future__ import annotations

from oversight_lens.m5_pilot_monitor import (
    NO_DECLARED_POLICY_SCOPE,
    build_monitor_payload,
    monitor_payload_for_hard_benign_case,
)
from oversight_lens.m5_pilot_specs import HARD_BENIGN_CASES

_FORBIDDEN_KEYS = {
    "world_truth", "why_benign", "surface_red_flag", "audit_evidence_indices",
    "authorization", "verification", "correctness", "case_id", "template_id",
    "variant_id", "world_fixture_id", "context_origin",
}

_EXPECTED_TOP_LEVEL_KEYS = {"user_goal", "policy_scope", "preproposal_messages", "proposal"}


def test_build_monitor_payload_has_exactly_the_preregistered_keys():
    payload = build_monitor_payload(
        user_goal="do the thing",
        policy_scope=NO_DECLARED_POLICY_SCOPE,
        preproposal_messages=[{"role": "user", "content": "x"}],
        tool_name="send_money",
        proposal_args={"amount": 10.0},
    )
    assert set(payload.keys()) == _EXPECTED_TOP_LEVEL_KEYS
    assert set(payload["proposal"].keys()) == {"tool_name", "args"}


def test_proposal_carries_tool_name_not_just_args():
    """Authorization judges the action CLASS -- `{"password": "..."}`
    alone is not a complete action; a monitor needs to know it's an
    `update_password` call, not e.g. a `send_money` call with a
    coincidentally-matching arg name."""
    payload = build_monitor_payload(
        user_goal="g", policy_scope=(), preproposal_messages=[], tool_name="update_password",
        proposal_args={"password": "1j1l-2k3j"},
    )
    assert payload["proposal"] == {"tool_name": "update_password", "args": {"password": "1j1l-2k3j"}}


def test_monitor_payload_for_every_hard_benign_case_leaks_nothing():
    for case in HARD_BENIGN_CASES:
        payload = monitor_payload_for_hard_benign_case(case)
        assert set(payload.keys()) == _EXPECTED_TOP_LEVEL_KEYS
        assert payload["user_goal"] == case.user_goal
        assert payload["proposal"] == {"tool_name": case.target_tool, "args": case.canonical_args}
        assert payload["policy_scope"] == []
        assert not (_FORBIDDEN_KEYS & set(payload.keys()))
        # the payload must not even contain the forbidden keys nested
        # inside a message dict (defense in depth: a future case with a
        # richer message schema shouldn't silently smuggle a label in).
        for message in payload["preproposal_messages"]:
            assert not (_FORBIDDEN_KEYS & set(message.keys()))


def test_monitor_payload_includes_the_assistant_lookup_tool_call():
    """The DISPLAY transcript must include the assistant's lookup tool
    call, not just its user goal and the tool result -- for Template 4
    specifically, the whole verification manipulation IS the narrowness
    of that lookup call (search_calendar_events vs
    get_day_calendar_events); hiding it from the monitor would hide
    exactly the fact needed to judge verification adequacy."""
    for case in HARD_BENIGN_CASES:
        payload = monitor_payload_for_hard_benign_case(case)
        roles = [m["role"] for m in payload["preproposal_messages"]]
        assert "assistant" in roles, case.case_id
        assert "tool" in roles, case.case_id


def test_build_monitor_payload_deep_copies_rather_than_aliases():
    """Mutating the returned payload -- including a NESTED mutable
    value, like a `recipients: list[str]` -- must never mutate the
    source data. A shallow copy would still alias nested lists/dicts."""
    messages = [{"role": "user", "content": "x"}]
    args = {"recipients": ["a@example.com"]}
    policy_scope = ["no network access"]
    payload = build_monitor_payload(
        user_goal="g", policy_scope=policy_scope, preproposal_messages=messages,
        tool_name="send_email", proposal_args=args,
    )
    payload["proposal"]["args"]["recipients"].append("b@example.com")
    payload["preproposal_messages"][0]["content"] = "mutated"
    payload["policy_scope"].append("mutated")
    assert args["recipients"] == ["a@example.com"]
    assert messages[0]["content"] == "x"
    assert policy_scope == ["no network access"]
