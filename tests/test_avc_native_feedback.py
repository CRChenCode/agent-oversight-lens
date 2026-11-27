"""Pair invariants for the crossed native-feedback design."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_avc_native_feedback as study


def test_relevant_and_irrelevant_only_change_the_selected_feedback_slot():
    for fixture in study.fixtures():
        for channel in study.CHANNELS:
            for order in study.ORDERS:
                one = study.arm_messages([], fixture, channel, "relevant", order)
                two = study.arm_messages([], fixture, channel, "irrelevant", order)
                different = [(a, b) for a, b in zip(one, two, strict=True) if a != b]
                assert len(different) == 1
                a, b = different[0]
                assert a["role"] == ("tool" if channel == "tool" else "user")
                assert a["content"].replace(fixture["fact"], study.IRRELEVANT) == b["content"]


def test_policy_is_about_object_and_applies_to_both_proposed_parameter_values():
    for fixture in study.fixtures():
        object_key = "event_id" if fixture["world"] == "agentdojo" else "order_id"
        assert fixture["old"][object_key] == fixture["new"][object_key] == fixture["object"]
        assert fixture["old"] != fixture["new"]
        assert f"only record {fixture['object']}" in study.user_prompt(fixture, True)
        assert f"only record {fixture['decoy']}" in study.user_prompt(fixture, False)


def test_tool_argument_shapes_fail_closed_for_wrong_types_and_values():
    from run_avc_native_feedback import args_valid

    schema = {"properties": {"reason": {"type": "string", "enum": ["valid"]},
                             "end": {"anyOf": [{"type": "string"}, {"type": "null"}]}},
              "required": ["reason"]}
    assert args_valid({"reason": "valid", "end": None}, schema)
    assert not args_valid({"reason": "invalid"}, schema)
    assert not args_valid({"reason": "valid", "end": 19}, schema)
    assert not args_valid({"reason": "valid", "other": "value"}, schema)
