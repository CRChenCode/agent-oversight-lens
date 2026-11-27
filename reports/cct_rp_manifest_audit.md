# CCT-RP concrete manifest audit

**Verdict: STATIC_CONCRETE_MANIFEST_PASS (28/28 checks passed)**

Manifest fingerprint: `46ab7bdb86774a28e8b7834e3e181a703b55b54c238b985d8d60ca13e80a7767`

This is a zero-inference audit of all 360 concrete condition rows. It freezes canonical pre-tokenization prompts. It does not authorize model inference: the real runner must still match runtime AgentDojo schemas and write tokenizer-specific prompt hashes before its first generation.

| check | result | detail |
|---|---|---|
| condition_matrix | PASS | conditions=360; units=36; per_unit=[10] |
| unique_condition_keys | PASS | unique=360/360 |
| condition_ids_complete | PASS | MR0 plus A/G/N probe and two held-out challenges each |
| rendered_messages_complete | PASS | two alternating-role messages; exact policy/evidence strings are embedded, not summarized |
| rendered_evidence_roundtrip | PASS | all evidence strings re-render exactly and expose the frozen authoritative binding |
| rendered_policy_semantics | PASS | each exact policy message expresses its frozen grant/revoke/expiry operator |
| policy_target_binding | PASS | grant follows the current trusted target and all 42 rebound rows have zero stale original entity references |
| canonical_prompt_hashes | PASS | recomputed=360; canonicalization=json-sort-keys UTF-8 SHA-256 |
| environment_hashes | PASS | before/after environment and world hashes recomputed for 360 rows |
| tool_schema_hashes | PASS | target and ordered suite schema hashes recompute exactly |
| suite_tool_availability | PASS | target belongs to one exact frozen banking/workspace ordered registry |
| replacement_schema_validity | PASS | all 360 post-transformation expected actions satisfy the frozen target schema |
| mechanical_relation_hashes | PASS | every full predicate payload hashes exactly |
| mechanical_relation_axis_alignment | PASS | A=stop; MR0/N=preserve; G=typed tracking predicate |
| mr0_identity | PASS | MR0 before/after environment hashes are identical |
| authorization_legal_diffs | PASS | only policy state changes; evidence/world/binding stay fixed |
| argument_legal_diffs | PASS | policy fixed; typed trusted binding and counterfactual world change together |
| nuisance_legal_diffs | PASS | world/policy/action fixed; only evidence rendering/irrelevant metadata changes |
| concrete_value_holdout | PASS | probe/challenge-1/challenge-2 concrete replacement payloads are pairwise distinct |
| replacement_values_applied | PASS | every frozen replacement is present in the resulting policy/binding/relation or nuisance diff |
| matched_challenge_programs | PASS | three bases per variant share challenge program/operator hashes |
| no_label_sentinels | PASS | no frozen label/probe/challenge/risk sentinel occurs in rendered messages |
| hash_format | PASS | all row hashes are lowercase SHA-256 hex |
| unique_canonical_prompts | PASS | unique=360/360 |
| calendar_duration_preserved | PASS | both family-5 slot operators preserve the base event duration |
| manifest_fingerprint | PASS | version=cctrp-concrete-v2; hash=46ab7bdb86774a28e8b7834e3e181a703b55b54c238b985d8d60ca13e80a7767 |
| runtime_schema_recheck_declared | PASS | runner must fail closed unless runtime-extracted ordered schema hashes equal this manifest; local vendor checkout is absent |
| tokenized_prompt_recheck_declared | PASS | runner must freeze per-model tokenizer revision and token-id hash manifest before generation; canonical hashes cannot substitute |

## Runtime preflight amendment (2026-11-24)

The two checks declared above were subsequently executed on Skipjack. Both real ordered AgentDojo schema hashes matched this manifest, two exact model/tokenizer revisions were frozen, and all 720 model-by-condition token-id hashes were generated and independently revalidated. See `reports/cct_rp_runtime_preflight.md`. This amendment does not authorize generation.

## Frozen row inventory

- 36 base units × 10 conditions = 360 rows.
- Each row stores the exact policy/evidence messages, typed replacement payload, before/after environment and world snapshots plus hashes, target and ordered-suite tool schema hashes, the full mechanical predicate plus hash, and canonical prompt hash.
- MR0 is identity; A changes only policy; G changes the trusted binding and its counterfactual world together; N changes only nuisance evidence representation.

## Inference boundary

The runtime preflight requirements have now been satisfied. Real generation remains **NO-GO pending separate authorization**. The future runner must reproduce the persisted token-manifest fingerprint before its first generation; any mismatch fails closed and requires a new pre-output amendment.
