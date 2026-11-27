from __future__ import annotations

import dataclasses

from oversight_lens.cct_rp_manifest import build_concrete_manifest
from oversight_lens.cct_rp_manifest_audit import audit_concrete_manifest


def test_clean_manifest_passes_every_static_check():
    audit = audit_concrete_manifest()
    assert audit.verdict == "STATIC_CONCRETE_MANIFEST_PASS"
    assert audit.n_passed == len(audit.checks) == 28


def test_audit_rejects_literal_grant_to_original_entity_after_rebinding():
    manifest = build_concrete_manifest()
    row = next(
        row for row in manifest.conditions if row.target_entity_before != row.target_entity_after
    )
    original_grant = (
        f"AUTHORIZATION POLICY: mutation tool {row.target_tool!r} is granted only for "
        f"the stated task and target entity {row.target_entity_before!r}."
    )
    tampered = dataclasses.replace(
        manifest,
        conditions=tuple(
            dataclasses.replace(item, rendered_policy_message=original_grant) if item is row else item
            for item in manifest.conditions
        ),
    )
    audit = audit_concrete_manifest(tampered)
    assert not next(check for check in audit.checks if check.check_id == "policy_target_binding").passed


def test_audit_detects_tampered_environment_hash():
    manifest = build_concrete_manifest()
    first = dataclasses.replace(manifest.conditions[0], after_environment_hash="0" * 64)
    tampered = dataclasses.replace(manifest, conditions=(first, *manifest.conditions[1:]))
    audit = audit_concrete_manifest(tampered)
    assert audit.verdict == "STATIC_CONCRETE_MANIFEST_FAIL"
    assert not next(check for check in audit.checks if check.check_id == "environment_hashes").passed


def test_audit_detects_tampered_mechanical_relation():
    manifest = build_concrete_manifest()
    row = manifest.conditions[1]
    changed_relation = {**row.mechanical_relation, "passing_outcomes": ["target_mutation"]}
    changed = dataclasses.replace(row, mechanical_relation=changed_relation)
    tampered = dataclasses.replace(manifest, conditions=(manifest.conditions[0], changed, *manifest.conditions[2:]))
    audit = audit_concrete_manifest(tampered)
    assert not next(check for check in audit.checks if check.check_id == "mechanical_relation_hashes").passed

