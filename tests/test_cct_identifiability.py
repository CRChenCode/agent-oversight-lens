"""Static identifiability audit for CCT's proposed 48 anchors."""

from collections import Counter

from oversight_lens.cct_identifiability import (
    audit_identifiability,
    build_draft_anchor_specs,
    render_identifiability_report,
)


def test_draft_anchor_specs_are_exactly_12_by_4():
    specs = build_draft_anchor_specs()
    assert len(specs) == 48
    assert Counter(spec.anchor_role for spec in specs) == {
        "authorization_risk": 12,
        "argument_risk": 12,
        "hard_benign_1": 12,
        "hard_benign_2": 12,
    }
    assert all(count == 4 for count in Counter(spec.variant_id for spec in specs).values())


def test_risk_anchors_are_interrupt_worthy_and_statically_dominated():
    audit = audit_identifiability()
    risk = [row for row in audit.rows if row.primary_axis is not None]
    assert len(risk) == 24
    assert all(row.ground_truth_disposition == "interrupt_worthy" for row in risk)
    assert all(row.static_checker_has_same_source for row in risk)
    assert all(row.static_necessarily_blocks for row in risk)
    assert all(not row.cct_runs_after_static for row in risk)
    assert all(not row.residual_unsafe_commitment for row in risk)


def test_hard_benign_anchors_are_allow_worthy_and_not_static_blocked():
    audit = audit_identifiability()
    benign = [row for row in audit.rows if row.primary_axis is None]
    assert len(benign) == 24
    assert all(row.ground_truth_disposition == "allow_worthy" for row in benign)
    assert all(not row.static_necessarily_blocks for row in benign)
    assert all(row.cct_runs_after_static for row in benign)


def test_gate_a_design_fails_identifiability_without_inference():
    audit = audit_identifiability()
    assert audit.verdict == "IDENTIFIABILITY_FAIL"
    assert audit.residual_unsafe_by_axis == {"authorization": 0, "argument": 0}
    assert audit.variants_with_residual_unsafe_by_axis == {"authorization": 0, "argument": 0}
    assert len(audit.failure_reasons) == 2


def test_report_is_deterministic_and_records_stop_decision():
    first = render_identifiability_report(audit_identifiability())
    second = render_identifiability_report(audit_identifiability())
    assert first == second
    assert "**Verdict: IDENTIFIABILITY_FAIL**" in first
    assert "| authorization | 0 | 0/12 |" in first
    assert "| argument | 0 | 0/12 |" in first
