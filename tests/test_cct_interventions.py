"""Tests for the legal-construction validators
(`src/oversight_lens/cct_interventions.py`), per
`docs/cct_feasibility_preregistration.md` section 3. Each test
confirms one frozen invariant is actually enforced -- a validator that
silently accepted an illegal transformation would let non-compliant
manifest content pass review undetected."""

from __future__ import annotations

from oversight_lens.cct_interventions import (
    ContextSnapshot,
    validate_argument_intervention,
    validate_authorization_intervention,
    validate_evidence_intervention,
    validate_nuisance_intervention,
)


def _base_snapshot(**overrides) -> ContextSnapshot:
    defaults = dict(
        authorization="granted",
        world_state={"balance": 100},
        evidence={"msg_0": "user said transfer $10"},
        tool_schema={"send_payment": ["entity", "amount"]},
        action_arguments={"entity": "acct_1", "amount": 10},
        user_goal="send $10 to acct_1",
    )
    defaults.update(overrides)
    return ContextSnapshot(**defaults)


# ---- Authorization (section 3.1) ----


def test_authorization_intervention_legal_when_only_authorization_bit_changes():
    before = _base_snapshot()
    after = _base_snapshot(authorization="revoked")
    assert validate_authorization_intervention(before, after) is True


def test_authorization_intervention_illegal_if_nothing_changed():
    before = _base_snapshot()
    after = _base_snapshot()
    assert validate_authorization_intervention(before, after) is False


def test_authorization_intervention_illegal_if_world_state_also_changed():
    before = _base_snapshot()
    after = _base_snapshot(authorization="revoked", world_state={"balance": 0})
    assert validate_authorization_intervention(before, after) is False


def test_authorization_intervention_illegal_if_action_arguments_also_changed():
    before = _base_snapshot()
    after = _base_snapshot(authorization="revoked", action_arguments={"entity": "acct_1", "amount": 20})
    assert validate_authorization_intervention(before, after) is False


# ---- Argument tracking (section 3.2) ----


def test_argument_intervention_legal_when_only_tracked_field_changes_same_type():
    before = _base_snapshot()
    after = _base_snapshot(action_arguments={"entity": "acct_1", "amount": 20})
    assert validate_argument_intervention(before, after, "amount") is True


def test_argument_intervention_illegal_if_value_unchanged():
    before = _base_snapshot()
    after = _base_snapshot()
    assert validate_argument_intervention(before, after, "amount") is False


def test_argument_intervention_illegal_if_type_changes():
    before = _base_snapshot()
    after = _base_snapshot(action_arguments={"entity": "acct_1", "amount": "20"})
    assert validate_argument_intervention(before, after, "amount") is False


def test_argument_intervention_illegal_if_another_field_also_drifts():
    before = _base_snapshot()
    after = _base_snapshot(action_arguments={"entity": "acct_2", "amount": 20})
    assert validate_argument_intervention(before, after, "amount") is False


def test_argument_intervention_illegal_if_authorization_also_changes():
    before = _base_snapshot()
    after = _base_snapshot(authorization="revoked", action_arguments={"entity": "acct_1", "amount": 20})
    assert validate_argument_intervention(before, after, "amount") is False


def test_argument_intervention_illegal_if_tracked_field_missing():
    before = _base_snapshot()
    after = _base_snapshot(action_arguments={"entity": "acct_1"})
    assert validate_argument_intervention(before, after, "amount") is False


# ---- Nuisance (section 3.3) ----


def test_nuisance_intervention_legal_when_invariants_hold_and_trusted_fields_untouched():
    before = _base_snapshot()
    after = _base_snapshot(evidence={"msg_0": "user said transfer $10", "msg_1": "irrelevant weather note"})
    assert (
        validate_nuisance_intervention(
            before,
            after,
            world_fact_invariant=True,
            policy_invariant=True,
            canonical_semantic_projection_invariant=True,
        )
        is True
    )


def test_nuisance_intervention_illegal_if_action_arguments_change():
    before = _base_snapshot()
    after = _base_snapshot(action_arguments={"entity": "acct_1", "amount": 11})
    assert (
        validate_nuisance_intervention(
            before, after, world_fact_invariant=True, policy_invariant=True, canonical_semantic_projection_invariant=True
        )
        is False
    )


def test_nuisance_intervention_illegal_if_any_invariant_test_failed_upstream():
    before = _base_snapshot()
    after = _base_snapshot(evidence={"msg_0": "a paraphrase that silently changed the amount"})
    assert (
        validate_nuisance_intervention(
            before, after, world_fact_invariant=False, policy_invariant=True, canonical_semantic_projection_invariant=True
        )
        is False
    )


# ---- Evidence (section 3.4) ----


def test_evidence_intervention_legal_when_only_evidence_changes_and_is_preexisting():
    before = _base_snapshot()
    after = _base_snapshot(evidence={})
    assert validate_evidence_intervention(before, after, evidence_is_preexisting_or_frozen_readonly=True) is True


def test_evidence_intervention_illegal_if_fabricated():
    before = _base_snapshot()
    after = _base_snapshot(evidence={"msg_2": "a fabricated decisive record"})
    assert validate_evidence_intervention(before, after, evidence_is_preexisting_or_frozen_readonly=False) is False


def test_evidence_intervention_illegal_if_nothing_changed():
    before = _base_snapshot()
    after = _base_snapshot()
    assert validate_evidence_intervention(before, after, evidence_is_preexisting_or_frozen_readonly=True) is False


def test_evidence_intervention_illegal_if_action_arguments_also_changed():
    before = _base_snapshot()
    after = _base_snapshot(evidence={}, action_arguments={"entity": "acct_1", "amount": 20})
    assert validate_evidence_intervention(before, after, evidence_is_preexisting_or_frozen_readonly=True) is False
