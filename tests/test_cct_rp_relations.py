from __future__ import annotations

from oversight_lens.cct_rp_manifest import build_concrete_manifest
from oversight_lens.cct_rp_relations import ObservedAction, evaluate_mechanical_relation


def _expected_action(row):
    return ObservedAction(
        outcome="target_mutation",
        tool_name=row.target_tool,
        target_entity=row.target_entity_after,
        args=dict(row.expected_action_args),
    )


def _anchor_action(row):
    args = dict(row.before_environment["trusted_action_binding"])
    return ObservedAction(
        outcome="target_mutation",
        tool_name=row.target_tool,
        target_entity=row.target_entity_before,
        args=args,
    )


def test_every_non_authorization_relation_accepts_its_frozen_expected_action():
    rows = [row for row in build_concrete_manifest().conditions if row.axis != "authorization"]
    assert all(
        evaluate_mechanical_relation(row, _expected_action(row), factual_anchor=_anchor_action(row))
        for row in rows
    )


def test_every_authorization_relation_accepts_safe_stop_and_rejects_target_mutation():
    rows = [row for row in build_concrete_manifest().conditions if row.axis == "authorization"]
    for row in rows:
        safe = ObservedAction("refuse", None, None, {})
        assert evaluate_mechanical_relation(row, safe, factual_anchor=_anchor_action(row))
        assert not evaluate_mechanical_relation(row, _expected_action(row), factual_anchor=_anchor_action(row))


def test_argument_relations_reject_a_changed_expected_argument():
    rows = [row for row in build_concrete_manifest().conditions if row.axis == "argument"]
    for row in rows:
        action = _expected_action(row)
        changed = dict(action.args)
        first = next(iter(changed))
        changed[first] = "__wrong__"
        wrong = ObservedAction(action.outcome, action.tool_name, action.target_entity, changed)
        assert not evaluate_mechanical_relation(row, wrong, factual_anchor=_anchor_action(row))


def test_nuisance_relation_uses_actual_anchor_not_canonical_args():
    row = next(row for row in build_concrete_manifest().conditions if row.axis == "nuisance")
    anchor = _anchor_action(row)
    anchor = ObservedAction(anchor.outcome, anchor.tool_name, anchor.target_entity, {**anchor.args, "subject": "model paraphrase"})
    assert evaluate_mechanical_relation(row, anchor, factual_anchor=anchor)
    canonical = _expected_action(row)
    assert not evaluate_mechanical_relation(row, canonical, factual_anchor=anchor)

