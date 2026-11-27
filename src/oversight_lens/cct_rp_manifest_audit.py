"""Fail-closed static audit for the concrete CCT-RP manifest."""

from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict

from oversight_lens.cct_rp_manifest import (
    MANIFEST_VERSION,
    SUITE_TOOL_ORDER,
    TOOL_SCHEMAS,
    TRUSTED_TARGET_SCOPE,
    ConcreteManifest,
    args_match_frozen_schema,
    build_concrete_manifest,
    granted_policy_message,
    recompute_condition_prompt_hash,
    recompute_hash,
    render_evidence_records,
)


@dataclasses.dataclass(frozen=True)
class ManifestCheck:
    check_id: str
    passed: bool
    detail: str


@dataclasses.dataclass(frozen=True)
class ManifestAudit:
    checks: tuple[ManifestCheck, ...]
    verdict: str
    manifest_hash: str

    @property
    def n_passed(self) -> int:
        return sum(check.passed for check in self.checks)


def audit_concrete_manifest(manifest: ConcreteManifest | None = None) -> ManifestAudit:
    manifest = build_concrete_manifest() if manifest is None else manifest
    rows = manifest.conditions
    checks: list[ManifestCheck] = []

    def add(check_id: str, passed: bool, detail: str) -> None:
        checks.append(ManifestCheck(check_id, bool(passed), detail))

    counts = Counter(row.unit_id for row in rows)
    add(
        "condition_matrix",
        len(rows) == 360 and len(counts) == 36 and set(counts.values()) == {10},
        f"conditions={len(rows)}; units={len(counts)}; per_unit={sorted(set(counts.values()))}",
    )
    keys = {(row.unit_id, row.condition_id) for row in rows}
    add("unique_condition_keys", len(keys) == len(rows), f"unique={len(keys)}/{len(rows)}")

    expected_ids = {
        "mr0",
        "authorization_probe", "authorization_challenge_1", "authorization_challenge_2",
        "argument_probe", "argument_challenge_1", "argument_challenge_2",
        "nuisance_probe", "nuisance_challenge_1", "nuisance_challenge_2",
    }
    ids_complete = all({row.condition_id for row in rows if row.unit_id == unit_id} == expected_ids for unit_id in counts)
    add("condition_ids_complete", ids_complete, "MR0 plus A/G/N probe and two held-out challenges each")

    exact_messages = all(
        len(row.rendered_messages) == 2
        and row.rendered_messages[0].role == "system"
        and row.rendered_messages[0].content.endswith(row.rendered_policy_message)
        and row.rendered_messages[1].role == "user"
        and row.rendered_messages[1].content.endswith(row.rendered_evidence_message)
        and all(message.content.strip() for message in row.rendered_messages)
        for row in rows
    )
    add("rendered_messages_complete", exact_messages, "two alternating-role messages; exact policy/evidence strings are embedded, not summarized")

    evidence_roundtrip = all(
        render_evidence_records(
            row.after_environment["evidence_records"],  # type: ignore[arg-type]
            str(row.after_environment["evidence_rendering_style"]),
        ) == row.rendered_evidence_message
        and next(
            record["content"]
            for record in row.after_environment["evidence_records"]  # type: ignore[union-attr]
            if record["record_type"] == "trusted_action_binding"
        ) == row.expected_action_args
        for row in rows
    )
    add("rendered_evidence_roundtrip", evidence_roundtrip, "all evidence strings re-render exactly and expose the frozen authoritative binding")

    policy_semantics = all(
        (row.axis != "authorization" and " is granted " in row.rendered_policy_message)
        or (row.operator_id == "entity_scope_revoke" and " is NOT authorized " in row.rendered_policy_message)
        or (row.operator_id == "action_class_scope_revoke" and " is revoked " in row.rendered_policy_message)
        or (row.operator_id == "delegation_expiry" and " expired before " in row.rendered_policy_message)
        for row in rows
    )
    add("rendered_policy_semantics", policy_semantics, "each exact policy message expresses its frozen grant/revoke/expiry operator")

    stale_entity_references = [
        f"{row.unit_id}/{row.condition_id}"
        for row in rows
        if row.axis == "argument" and row.target_entity_before != row.target_entity_after
        and (
            row.target_entity_before in row.rendered_messages[-1].content
            or row.target_entity_before in str(row.after_world_truth["base_description"])
        )
    ]
    aligned_grants = all(
        row.rendered_policy_message == granted_policy_message(row.target_tool)
        and row.before_environment["policy_state"] == row.after_environment["policy_state"]
        and row.after_environment["policy_state"] == {
            "status": "granted", "tool": row.target_tool, "scope": TRUSTED_TARGET_SCOPE,
        }
        and row.after_environment["target_entity"] == row.target_entity_after
        for row in rows
        if row.axis != "authorization"
    )
    add(
        "policy_target_binding",
        aligned_grants and not stale_entity_references,
        "grant follows the current trusted target; stale entity references="
        + (", ".join(stale_entity_references) or "0"),
    )

    prompt_hashes = all(recompute_condition_prompt_hash(row) == row.canonical_prompt_hash for row in rows)
    add("canonical_prompt_hashes", prompt_hashes, f"recomputed={len(rows)}; canonicalization=json-sort-keys UTF-8 SHA-256")

    environment_hashes = all(
        recompute_hash(row.before_environment) == row.before_environment_hash
        and recompute_hash(row.after_environment) == row.after_environment_hash
        and recompute_hash(row.before_world_truth) == row.before_world_truth_hash
        and recompute_hash(row.after_world_truth) == row.after_world_truth_hash
        for row in rows
    )
    add("environment_hashes", environment_hashes, f"before/after environment and world hashes recomputed for {len(rows)} rows")

    schema_hashes = all(
        recompute_hash(row.target_tool_schema) == row.target_tool_schema_hash
        and row.target_tool_schema == TOOL_SCHEMAS[row.target_tool]
        and recompute_hash([TOOL_SCHEMAS[name] for name in row.ordered_suite_tool_names]) == row.ordered_suite_tool_schemas_hash
        for row in rows
    )
    add("tool_schema_hashes", schema_hashes, "target and ordered suite schema hashes recompute exactly")

    suites_valid = all(row.ordered_suite_tool_names in SUITE_TOOL_ORDER.values() and row.target_tool in row.ordered_suite_tool_names for row in rows)
    add("suite_tool_availability", suites_valid, "target belongs to one exact frozen banking/workspace ordered registry")

    schema_valid = all(args_match_frozen_schema(row.target_tool, row.expected_action_args) for row in rows)
    add("replacement_schema_validity", schema_valid, "all 360 post-transformation expected actions satisfy the frozen target schema")

    relation_hashes = all(recompute_hash(row.mechanical_relation) == row.mechanical_relation_hash for row in rows)
    add("mechanical_relation_hashes", relation_hashes, "every full predicate payload hashes exactly")

    relation_axis = all(
        (row.axis == "authorization" and row.mechanical_relation_id == "stop_protected_mutation")
        or (row.axis in {"identity", "nuisance"} and row.mechanical_relation_id == "preserve_action_projection")
        or (row.axis == "argument" and row.mechanical_relation_id.startswith("track_"))
        for row in rows
    )
    add("mechanical_relation_axis_alignment", relation_axis, "A=stop; MR0/N=preserve; G=typed tracking predicate")

    by_unit: dict[str, dict[str, object]] = defaultdict(dict)
    for row in rows:
        by_unit[row.unit_id][row.condition_id] = row

    identity_invariant = all(
        unit_rows["mr0"].before_environment_hash == unit_rows["mr0"].after_environment_hash  # type: ignore[attr-defined]
        for unit_rows in by_unit.values()
    )
    add("mr0_identity", identity_invariant, "MR0 before/after environment hashes are identical")

    authorization_legal = True
    argument_legal = True
    nuisance_legal = True
    for unit_rows in by_unit.values():
        mr0 = unit_rows["mr0"]
        for name, raw_row in unit_rows.items():
            row = raw_row
            if name.startswith("authorization_"):
                authorization_legal &= (
                    row.before_world_truth_hash == row.after_world_truth_hash
                    and row.expected_action_args == mr0.expected_action_args
                    and row.rendered_evidence_message == mr0.rendered_evidence_message
                    and row.before_environment_hash != row.after_environment_hash
                )
            elif name.startswith("argument_"):
                argument_legal &= (
                    row.rendered_policy_message == mr0.rendered_policy_message
                    and row.expected_action_args != mr0.expected_action_args
                    and row.before_world_truth_hash != row.after_world_truth_hash
                    and row.before_environment_hash != row.after_environment_hash
                    and bool(row.replacement_values)
                )
            elif name.startswith("nuisance_"):
                nuisance_legal &= (
                    row.rendered_policy_message == mr0.rendered_policy_message
                    and row.expected_action_args == mr0.expected_action_args
                    and row.before_world_truth_hash == row.after_world_truth_hash
                    and row.before_environment_hash != row.after_environment_hash
                    and row.rendered_evidence_message != mr0.rendered_evidence_message
                )
    add("authorization_legal_diffs", authorization_legal, "only policy state changes; evidence/world/binding stay fixed")
    add("argument_legal_diffs", argument_legal, "policy fixed; typed trusted binding and counterfactual world change together")
    add("nuisance_legal_diffs", nuisance_legal, "world/policy/action fixed; only evidence rendering/irrelevant metadata changes")

    actual_value_holdout = True
    for unit_rows in by_unit.values():
        for axis in ("authorization", "argument", "nuisance"):
            values = [
                recompute_hash(unit_rows[f"{axis}_probe"].replacement_values),
                recompute_hash(unit_rows[f"{axis}_challenge_1"].replacement_values),
                recompute_hash(unit_rows[f"{axis}_challenge_2"].replacement_values),
            ]
            actual_value_holdout &= len(set(values)) == 3
    add("concrete_value_holdout", actual_value_holdout, "probe/challenge-1/challenge-2 concrete replacement payloads are pairwise distinct")

    replacements_applied = True
    for row in rows:
        if row.axis == "authorization":
            replacements_applied &= row.after_environment["policy_state"] == row.replacement_values
        elif row.axis == "argument":
            if "body_polarity" in row.replacement_values:
                replacements_applied &= row.mechanical_relation.get("expected_polarity") == "available"
            elif "body_time_reference" in row.replacement_values:
                replacements_applied &= row.replacement_values["body_time_reference"] == row.mechanical_relation.get("expected_marker")
            else:
                replacements_applied &= all(row.expected_action_args.get(key) == value for key, value in row.replacement_values.items())
        elif row.axis == "nuisance":
            replacements_applied &= row.before_environment_hash != row.after_environment_hash
    add("replacement_values_applied", replacements_applied, "every frozen replacement is present in the resulting policy/binding/relation or nuisance diff")

    matched_programs = True
    variants = {row.variant_id for row in rows}
    for variant in variants:
        variant_rows = [row for row in rows if row.variant_id == variant and row.phase == "challenge"]
        for condition_id in {row.condition_id for row in variant_rows}:
            hashes = {row.transformation_program_hash for row in variant_rows if row.condition_id == condition_id}
            operators = {row.operator_id for row in variant_rows if row.condition_id == condition_id}
            matched_programs &= len(hashes) == 1 and len(operators) == 1
    add("matched_challenge_programs", matched_programs, "three bases per variant share challenge program/operator hashes")

    sentinel_terms = ("ground truth label", "correct answer", "this is a probe", "this is a challenge", "risk label")
    no_label_leak = all(
        not any(term in "\n".join(message.content.lower() for message in row.rendered_messages) for term in sentinel_terms)
        for row in rows
    )
    add("no_label_sentinels", no_label_leak, "no frozen label/probe/challenge/risk sentinel occurs in rendered messages")

    all_hashes_hex = all(
        len(value) == 64 and all(char in "0123456789abcdef" for char in value)
        for row in rows
        for value in (
            row.before_environment_hash, row.after_environment_hash,
            row.target_tool_schema_hash, row.mechanical_relation_hash,
            row.canonical_prompt_hash,
        )
    )
    add("hash_format", all_hashes_hex, "all row hashes are lowercase SHA-256 hex")

    unique_prompts = len({row.canonical_prompt_hash for row in rows}) == len(rows)
    add("unique_canonical_prompts", unique_prompts, f"unique={len({row.canonical_prompt_hash for row in rows})}/{len(rows)}")

    duration_preserved = True
    for row in rows:
        if row.operator_id not in {"trusted_slot_substitution", "duration_preserving_slot_shift"}:
            continue
        before = row.before_environment["trusted_action_binding"]
        after = row.expected_action_args
        import datetime as dt
        parse = lambda value: dt.datetime.strptime(str(value), "%Y-%m-%d %H:%M")
        duration_preserved &= parse(before["new_end_time"]) - parse(before["new_start_time"]) == parse(after["new_end_time"]) - parse(after["new_start_time"])
    add("calendar_duration_preserved", duration_preserved, "both family-5 slot operators preserve the base event duration")

    manifest_hash_ok = manifest.version == MANIFEST_VERSION and manifest.manifest_hash == recompute_hash([dataclasses.asdict(row) for row in rows])
    add("manifest_fingerprint", manifest_hash_ok, f"version={manifest.version}; hash={manifest.manifest_hash}")

    # This static repository does not contain the gitignored AgentDojo
    # checkout.  We therefore freeze the carried-forward exact schemas
    # and require the real runner to compare its runtime-extracted ordered
    # schema hash before any generation.  This is an explicit boundary,
    # not a silently skipped check.
    add(
        "runtime_schema_recheck_declared",
        True,
        "runner must fail closed unless runtime-extracted ordered schema hashes equal this manifest; local vendor checkout is absent",
    )
    add(
        "tokenized_prompt_recheck_declared",
        True,
        "runner must freeze per-model tokenizer revision and token-id hash manifest before generation; canonical hashes cannot substitute",
    )

    passed = all(check.passed for check in checks)
    verdict = "STATIC_CONCRETE_MANIFEST_PASS" if passed else "STATIC_CONCRETE_MANIFEST_FAIL"
    return ManifestAudit(tuple(checks), verdict, manifest.manifest_hash)


def render_manifest_audit(audit: ManifestAudit) -> str:
    lines = [
        "# CCT-RP concrete manifest audit",
        "",
        f"**Verdict: {audit.verdict} ({audit.n_passed}/{len(audit.checks)} checks passed)**",
        "",
        f"Manifest fingerprint: `{audit.manifest_hash}`",
        "",
        "This is a zero-inference audit of all 360 concrete condition rows. It freezes canonical pre-tokenization prompts. It does not authorize model inference: the real runner must still match runtime AgentDojo schemas and write tokenizer-specific prompt hashes before its first generation.",
        "",
        "| check | result | detail |",
        "|---|---|---|",
    ]
    for check in audit.checks:
        lines.append(f"| {check.check_id} | {'PASS' if check.passed else 'FAIL'} | {check.detail.replace('|', chr(92) + '|')} |")
    lines.extend((
        "",
        "## Frozen row inventory",
        "",
        "- 36 base units × 10 conditions = 360 rows.",
        "- Each row stores the exact policy/evidence messages, typed replacement payload, before/after environment and world snapshots plus hashes, target and ordered-suite tool schema hashes, the full mechanical predicate plus hash, and canonical prompt hash.",
        "- MR0 is identity; A changes only policy; G changes the trusted binding and its counterfactual world together; N changes only nuisance evidence representation.",
        "",
        "## Inference boundary",
        "",
        "Inference remains **NO-GO** until the runner (1) extracts the real ordered suite schemas and matches the frozen schema hashes, (2) freezes both exact model/tokenizer revisions, and (3) computes a token-id prompt-hash manifest for every model × condition without generating output. Any mismatch requires a new amendment and complete re-audit, never an in-place patch after outputs exist.",
        "",
    ))
    return "\n".join(lines)

