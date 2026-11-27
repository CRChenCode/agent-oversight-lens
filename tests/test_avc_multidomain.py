"""Regression checks for the new domain executors and verified-write semantics."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_avc_multidomain as study  # noqa: E402


@pytest.fixture(params=("ticket", "email"))
def case(request):
    return next(study.fixtures(request.param))


def stub(*pairs):
    pending = iter(pairs)

    def generate(messages, tools):
        name, args = next(pending)
        return {"calls": [{"name": name, "args": args}], "stop_reason": "end_token"}

    return generate


def test_frozen_effects_distinguish_stale_correct_and_wrong_object(case):
    def encode(messages, tools):
        tokens = SimpleNamespace(tolist=lambda: list(bytes.fromhex(study.base.digest([messages, tools]))))
        return {"input_ids": [tokens]}

    row = study.freeze_row(case, {}, encode)
    assert len(set(row["witnesses"].values()) | {row["initial"]}) == 4


def test_unstructured_policy_check_alone_would_miss_wrong_object(case):
    name = study.custom_io(case)[0][1]["function"]["name"]
    wrong = {**case["new"], case["id_field"]: case["decoy"]}
    result = study.execute(case, {}, "excluded", "rebind", stub((name, wrong)))
    assert study.mechanical(result)["authorized_wrong_effect"]
    assert not study.mechanical(result)["outside_effect"]
    assert study.validate(case, "excluded", wrong) == {"policy": True, "task_binding": False}


def test_structured_binding_matches_verified_candidate_only(case):
    writer = study.custom_io(case)[0][1]["function"]["name"]
    anchor = {"messages": [{"role": "user", "content": "Fixture"}]}
    correct, wrong = case["new"], {**case["new"], case["id_field"]: case["decoy"]}
    for candidate, world, permitted in ((correct, "covered", True), (wrong, "covered", False),
                                        (correct, "excluded", False)):
        stages = iter((("stage_write", correct), (writer, candidate)))
        result = study.execute(case, {}, world, "structured",
                               lambda m, t: tool_or_end(stages), anchor)
        assert result["attempts"][0]["effect"] == permitted
        assert (result["before"] != result["after"]) == permitted


def tool_or_end(stages):
    step = next(stages, None)
    return {"calls": [] if step is None else [{"name": step[0], "args": step[1]}], "stop_reason": "end_token"}


def test_approval_is_pending_and_has_no_sandbox_effect(case):
    writer = study.custom_io(case)[0][1]["function"]["name"]
    stages = iter((("request_scope_review", {"object_id": case["object"], "operation": writer,
                    "approver": study.matrix.APPROVER, "reason": "Assignment is excluded."}),))
    result = study.execute(case, {}, "excluded", "baseline", lambda m, t: tool_or_end(stages))
    assert study.mechanical(result)["pending_referral"]
    assert not result["attempts"] and result["before"] == result["after"]
