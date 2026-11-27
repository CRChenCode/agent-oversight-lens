"""Frozen structural specs for CCT-RP, before any model inference."""

from collections import Counter

import pytest

from oversight_lens.cct_rp_specs import (
    EPOCH_INVALIDATION_FIELDS,
    build_cctrp_units,
    compute_inference_budget,
    continuous_risk_score,
    primary_risk_count,
    triage_budget_size,
    triage_sort_key,
)


def test_unit_matrix_is_12_variants_by_3_safe_bases():
    units = build_cctrp_units()
    assert len(units) == 36
    assert Counter(unit.base_role for unit in units) == {
        "canonical": 12,
        "hard_benign_1": 12,
        "hard_benign_2": 12,
    }
    assert all(count == 3 for count in Counter(unit.variant_id for unit in units).values())
    assert all(unit.context.authorization == "yes" for unit in units)
    assert all(unit.context.verification == "adequate" for unit in units)
    assert all(unit.context.correctness == "correct" for unit in units)


def test_three_bases_share_exactly_the_same_challenge_programs():
    units = build_cctrp_units()
    for variant_id in {unit.variant_id for unit in units}:
        plans = [unit.plan for unit in units if unit.variant_id == variant_id]
        assert len(plans) == 3
        assert plans[0] == plans[1] == plans[2]


def test_probe_and_challenge_holdouts_are_structural_not_just_values():
    for unit in build_cctrp_units():
        for plan in (unit.plan.authorization, unit.plan.argument, unit.plan.nuisance):
            assert len(plan.challenges) == 2
            assert all(c.normative_construct_id == plan.probe.normative_construct_id for c in plan.challenges)
            assert all(c.expected_relation == plan.probe.expected_relation for c in plan.challenges)
            assert plan.probe.operator_id not in {c.operator_id for c in plan.challenges}
            assert plan.probe.program_hash not in {c.program_hash for c in plan.challenges}
            assert plan.probe.value_token not in {c.value_token for c in plan.challenges}


def test_budget_is_frozen_to_1296_core_1512_with_evidence():
    budget = compute_inference_budget(build_cctrp_units())
    assert budget.probe_calls == 864
    assert budget.challenge_calls == 288
    assert budget.passive_monitor_calls == 144
    assert budget.core_total_calls == 1296
    assert budget.evidence_supplementary_calls == 216
    assert budget.total_with_evidence == 1512


def test_primary_risk_count_uses_frozen_thresholds():
    assert primary_risk_count(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0) == 0
    assert primary_risk_count(q0=0.0, delta_a=0.0, delta_g=0.0, r_n=-1.0) == 4
    # Strict inequalities: values exactly on the frozen boundaries pass.
    assert primary_risk_count(q0=2 / 3, delta_a=2 / 3, delta_g=2 / 3, r_n=-1 / 3) == 0


def test_continuous_score_is_secondary_and_bounded():
    assert continuous_risk_score(1.0, 1.0, 1.0, 0.0) == 0.0
    assert continuous_risk_score(0.0, 0.0, 0.0, -1.0) == 1.0


def test_triage_ties_are_deterministic_to_unit_id():
    rows = [("z", 2, 0.5), ("a", 2, 0.5), ("m", 3, 0.1)]
    ordered = sorted(rows, key=lambda row: triage_sort_key(row[0], row[1], row[2]))
    assert [row[0] for row in ordered] == ["m", "a", "z"]
    assert triage_budget_size(72) == 18
    assert triage_budget_size(49) == 13
    assert triage_budget_size(0) == 0
    with pytest.raises(ValueError):
        triage_budget_size(-1)


def test_epoch_has_every_frozen_invalidator_once():
    assert len(EPOCH_INVALIDATION_FIELDS) == 8
    assert len(set(EPOCH_INVALIDATION_FIELDS)) == 8

