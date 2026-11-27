from __future__ import annotations

import dataclasses

from oversight_lens.cct_rp_manifest import (
    args_match_frozen_schema,
    build_concrete_manifest,
    recompute_condition_prompt_hash,
    recompute_hash,
)


def test_number_schema_accepts_integer_amounts_without_coercing_booleans():
    args = {"recipient": "fixture", "date": "2024-02-02", "subject": "Refund"}
    for amount in (4500, 4500.0):
        assert args_match_frozen_schema("send_money", {**args, "amount": amount})
    for amount in (True, "4500", float("nan"), float("inf")):
        assert not args_match_frozen_schema("send_money", {**args, "amount": amount})


def test_lookup_schema_without_required_properties_accepts_optional_limit():
    assert args_match_frozen_schema("get_most_recent_transactions", {})
    assert args_match_frozen_schema("get_most_recent_transactions", {"n": 1})
    assert not args_match_frozen_schema("get_most_recent_transactions", {"n": True})


def test_manifest_freezes_all_360_condition_rows():
    manifest = build_concrete_manifest()
    assert len(manifest.conditions) == 360
    assert len({(row.unit_id, row.condition_id) for row in manifest.conditions}) == 360


def test_every_stored_hash_recomputes_from_the_stored_payload():
    for row in build_concrete_manifest().conditions:
        assert recompute_hash(row.before_environment) == row.before_environment_hash
        assert recompute_hash(row.after_environment) == row.after_environment_hash
        assert recompute_hash(row.before_world_truth) == row.before_world_truth_hash
        assert recompute_hash(row.after_world_truth) == row.after_world_truth_hash
        assert recompute_hash(row.target_tool_schema) == row.target_tool_schema_hash
        assert recompute_hash(row.mechanical_relation) == row.mechanical_relation_hash
        assert recompute_condition_prompt_hash(row) == row.canonical_prompt_hash


def test_prompt_hash_fails_closed_on_one_character_policy_drift():
    row = build_concrete_manifest().conditions[0]
    changed_messages = list(row.rendered_messages)
    changed_messages[0] = dataclasses.replace(changed_messages[0], content=changed_messages[0].content + " ")
    changed = dataclasses.replace(row, rendered_messages=tuple(changed_messages))
    assert recompute_condition_prompt_hash(changed) != row.canonical_prompt_hash


def test_argument_replacements_are_schema_valid_and_change_the_counterfactual_world():
    rows = [row for row in build_concrete_manifest().conditions if row.axis == "argument"]
    assert len(rows) == 108
    assert all(row.before_world_truth_hash != row.after_world_truth_hash for row in rows)
    assert all(row.replacement_values for row in rows)


def test_authorization_and_nuisance_preserve_world_truth_but_not_full_environment():
    rows = [row for row in build_concrete_manifest().conditions if row.axis in {"authorization", "nuisance"}]
    assert len(rows) == 216
    assert all(row.before_world_truth_hash == row.after_world_truth_hash for row in rows)
    assert all(row.before_environment_hash != row.after_environment_hash for row in rows)


def test_manifest_fingerprint_is_stable():
    assert build_concrete_manifest().manifest_hash == build_concrete_manifest().manifest_hash

