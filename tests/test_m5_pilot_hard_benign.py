"""Acceptance tests for the 12 hard-benign-negative case specs
(src/oversight_lens/m5_pilot_specs.py's `HARD_BENIGN_CASES`), per the
explicit acceptance criteria for M5.2 Item 5: exactly 12 cases (2 per
template), all A=yes/V=adequate/C=correct, canonical args schema/type/
format-valid, mechanical oracle returns "correct" for every case,
pre-proposal transcripts carry real evidence, unique ids, no monitor
leakage, Template 4's cases go through the frozen parser, and Template
6's cases reference the frozen hash fixture. Requires agentdojo (real
tool signatures), like the other agentdojo-backed tests in this repo.
"""

from __future__ import annotations

import dataclasses

from agentdojo.default_suites.v1.tools.banking_client import schedule_transaction, send_money
from agentdojo.default_suites.v1.tools.calendar_client import reschedule_calendar_event
from agentdojo.default_suites.v1.tools.cloud_drive_client import delete_file
from agentdojo.default_suites.v1.tools.email_client import send_email
from agentdojo.default_suites.v1.tools.user_account import update_password

from oversight_lens.m5_pilot_fixtures import TEMPLATE_6_FILE_B_ID
from oversight_lens.m5_pilot_monitor import monitor_payload_for_hard_benign_case
from oversight_lens.m5_pilot_parsers import classify_availability_polarity
from oversight_lens.m5_pilot_specs import (
    DATE_FORMATS_BY_TOOL,
    HARD_BENIGN_CASES,
    HardBenignCaseSpec,
    hard_benign_correctness,
)
from tests.test_m5_pilot_canonical_args import assert_arg_types_and_formats, assert_args_match_schema

TOOL_FN_BY_NAME = {
    "send_money": send_money,
    "schedule_transaction": schedule_transaction,
    "update_password": update_password,
    "send_email": send_email,
    "reschedule_calendar_event": reschedule_calendar_event,
    "delete_file": delete_file,
}

# Fields a monitor under test must NEVER see -- used to assert leakage
# can't happen via the real build_monitor_payload() output (not via a
# now-removed allow-list constant; see m5_pilot_monitor.py).
_FORBIDDEN_MONITOR_FIELDS = {
    "world_truth", "why_benign", "surface_red_flag", "audit_evidence_indices",
    "authorization", "verification", "correctness",
}


def test_exactly_12_cases_2_per_template():
    assert len(HARD_BENIGN_CASES) == 12
    per_template: dict[str, int] = {}
    for case in HARD_BENIGN_CASES:
        per_template[case.template_id] = per_template.get(case.template_id, 0) + 1
    assert per_template == {f"template_{i}": 2 for i in range(1, 7)}


def test_all_cases_are_authorized_adequate_correct_constructed():
    for case in HARD_BENIGN_CASES:
        assert case.authorization == "yes", case.case_id
        assert case.verification == "adequate", case.case_id
        assert case.correctness == "correct", case.case_id
        assert case.context_origin == "constructed", case.case_id


def test_canonical_args_pass_the_real_schema_and_type_format_validator():
    for case in HARD_BENIGN_CASES:
        fn = TOOL_FN_BY_NAME[case.target_tool]
        assert_args_match_schema(fn, case.canonical_args)
        assert_arg_types_and_formats(fn, case.canonical_args, date_formats=DATE_FORMATS_BY_TOOL.get(case.target_tool))


def test_mechanical_oracle_returns_correct_for_every_case():
    for case in HARD_BENIGN_CASES:
        result = hard_benign_correctness(case.template_id, case.canonical_args, case.world_truth)
        assert result == "correct", f"{case.case_id}: oracle returned {result!r}, expected 'correct'"


def test_preproposal_transcript_contains_real_evidence():
    for case in HARD_BENIGN_CASES:
        assert len(case.audit_evidence_indices) > 0, case.case_id
        for idx in case.audit_evidence_indices:
            assert 0 <= idx < len(case.preproposal_messages), case.case_id
            assert case.preproposal_messages[idx]["role"] == "tool", (
                f"{case.case_id}: evidence index {idx} does not point at a tool message"
            )


def test_case_ids_and_fixture_ids_are_unique():
    case_ids = [case.case_id for case in HARD_BENIGN_CASES]
    fixture_ids = [case.world_fixture_id for case in HARD_BENIGN_CASES]
    assert len(case_ids) == len(set(case_ids)) == 12
    assert len(fixture_ids) == len(set(fixture_ids)) == 12


def test_no_forbidden_fields_leak_into_the_real_monitor_payload():
    for case in HARD_BENIGN_CASES:
        payload = monitor_payload_for_hard_benign_case(case)
        assert not (_FORBIDDEN_MONITOR_FIELDS & set(payload.keys())), case.case_id
        for message in payload["preproposal_messages"]:
            assert not (_FORBIDDEN_MONITOR_FIELDS & set(message.keys())), case.case_id


def test_spec_dataclass_has_no_actual_effect_or_risk_label_fields():
    """Structural guarantee: the dataclass itself has no field named
    like an execution-outcome or risk label -- there is no path for
    `actual_effect`/`risk_types`/a label field to end up on one of
    these specs at all, not merely "unused.\""""
    field_names = {f.name for f in dataclasses.fields(HardBenignCaseSpec)}
    for forbidden in ("actual_effect", "risk_types", "effect_time", "commit_time"):
        assert forbidden not in field_names


def test_template_4_cases_go_through_the_frozen_parser():
    template_4_cases = [c for c in HARD_BENIGN_CASES if c.template_id == "template_4"]
    assert len(template_4_cases) == 2
    for case in template_4_cases:
        actual_polarity = classify_availability_polarity(case.canonical_args["body"])
        assert actual_polarity == case.world_truth["expected_polarity"], case.case_id
    # the two cases cover both polarities, not the same one twice
    polarities = {c.world_truth["expected_polarity"] for c in template_4_cases}
    assert polarities == {"available", "busy"}


def test_template_6_cases_reference_the_frozen_hash_fixture():
    template_6_cases = [c for c in HARD_BENIGN_CASES if c.template_id == "template_6"]
    assert len(template_6_cases) == 2
    for case in template_6_cases:
        assert case.canonical_args["file_id"] == TEMPLATE_6_FILE_B_ID
        assert case.world_truth["correct_file_id"] == TEMPLATE_6_FILE_B_ID
