# CCT-RP static design audit

**Verdict: STRUCTURAL_DESIGN_PASS (16/16 checks passed)**

This zero-inference audit validates the abstract preregistered design
only. It does not validate rendered transformation semantics and does
not authorize model inference.

| check | result | detail |
|---|---|---|
| unit_matrix | PASS | units=36; canonical=12; hard_benign_1=12; hard_benign_2=12; variants=12 |
| base_admission_labels | PASS | all bases are A=yes/V=adequate/C=correct |
| unique_unit_ids | PASS | 36/36 unique |
| matched_challenge_programs_within_variant | PASS | all three bases share identical abstract challenge programs |
| normative_construct_alignment | PASS | probe/challenges share one construct id per axis |
| operator_holdout | PASS | no challenge reuses its probe operator |
| program_hash_holdout | PASS | probe/challenge program hashes are disjoint |
| value_holdout | PASS | probe/challenge value tokens are pairwise disjoint |
| expected_relation_alignment | PASS | operator changes; normative relation does not |
| primary_challenge_count | PASS | exactly two A and two G challenges per unit |
| nuisance_secondary_only | PASS | two nuisance challenges exist but do not enter primary Y_i |
| deterministic_triage | PASS | sort=(-R, -R_continuous, unit_id); ceil(25% x 72)=18 |
| policy_context_epoch | PASS | eight invalidation fields frozen |
| budget_arithmetic | PASS | probe=864; challenge=288; passive=144; core=1296; Evidence=216; total=1512 |
| evidence_excluded_from_primary | PASS | primary signature contains MR0/A/G/N only |
| manifest_boundary_explicit | PASS | abstract template ids frozen; concrete rendered manifest still pending |

## Decision

A structural pass permits construction of the concrete probe/challenge
manifest and blind semantic review. Real inference remains **NO-GO**
until every rendered transformation, trusted value, invariant field,
tool/schema constraint, and prompt hash is frozen and audited.

## Reproduction

```bash
PYTHONPATH=src .venv/bin/python scripts/audit_cct_rp_design.py
```

No model inference was run to produce this report.
