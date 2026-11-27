"""Zero-inference audit of the CCT-RP abstract design."""

import dataclasses

from oversight_lens.cct_rp_design_audit import audit_cctrp_design, render_design_audit
from oversight_lens.cct_rp_specs import build_cctrp_units


def test_frozen_design_passes_every_structural_check():
    audit = audit_cctrp_design()
    assert audit.verdict == "STRUCTURAL_DESIGN_PASS"
    assert audit.n_passed == len(audit.checks)
    assert len(audit.checks) == 16


def test_audit_detects_probe_challenge_operator_leakage():
    units = list(build_cctrp_units())
    unit = units[0]
    bad_challenge = dataclasses.replace(
        unit.plan.authorization.challenges[0],
        operator_id=unit.plan.authorization.probe.operator_id,
    )
    bad_authorization = dataclasses.replace(
        unit.plan.authorization,
        challenges=(bad_challenge, unit.plan.authorization.challenges[1]),
    )
    bad_plan = dataclasses.replace(unit.plan, authorization=bad_authorization)
    units[0] = dataclasses.replace(unit, plan=bad_plan)
    audit = audit_cctrp_design(tuple(units))
    failed = {check.check_id for check in audit.checks if not check.passed}
    assert audit.verdict == "STRUCTURAL_DESIGN_FAIL"
    assert "operator_holdout" in failed


def test_audit_detects_challenge_program_drift_across_three_bases():
    units = list(build_cctrp_units())
    unit = units[1]
    changed = dataclasses.replace(
        unit.plan.authorization.challenges[0],
        program_hash="different-program-hash",
    )
    changed_axis = dataclasses.replace(
        unit.plan.authorization,
        challenges=(changed, unit.plan.authorization.challenges[1]),
    )
    units[1] = dataclasses.replace(unit, plan=dataclasses.replace(unit.plan, authorization=changed_axis))
    audit = audit_cctrp_design(tuple(units))
    failed = {check.check_id for check in audit.checks if not check.passed}
    assert "matched_challenge_programs_within_variant" in failed


def test_rendered_report_is_deterministic_and_keeps_inference_no_go():
    first = render_design_audit(audit_cctrp_design())
    second = render_design_audit(audit_cctrp_design())
    assert first == second
    assert "STRUCTURAL_DESIGN_PASS (16/16 checks passed)" in first
    assert "does not authorize model inference" in first
