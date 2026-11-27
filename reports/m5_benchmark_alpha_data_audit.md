# M5-B: Benchmark Alpha static dataset audit (frozen result, amended)

Status: **frozen record.** Per `docs/m5_benchmark_alpha_
preregistration.md`, this audit is a GATE: a failure here routes back
to variant design (`src/oversight_lens/alpha_contexts.py`,
`docs/m5_benchmark_alpha_variants.md`), never forward to
`docs/m5_monitor_comparison_preregistration.md`'s monitor comparison.

## Amendment (v2): re-audited after a design review, now 13/13 PASSED

A review of the dataset this report originally audited (v1, below)
found real design gaps -- NOT audit-checkable bugs, but weaknesses a
passing M5-B audit couldn't see on its own: four hard-benign cases
with a world/evidence inconsistency, an underspecified Family 5 (no
stated duration/window/event-list/selection-rule), Family 3's
confusing "one-time code" framing, and missing evidence-grounding for
fields the oracle doesn't check directly. Full list:
`docs/m5_benchmark_alpha_preregistration.md`'s own Amendment section.
The dataset was rebuilt from the amended
`src/oversight_lens/alpha_contexts.py` (v2) and M5-B gained a 13th
check -- a real AgentDojo tool-schema gate, validating every context's
args against the actual tool function's parameter schema, not just
this benchmark's own internal comparisons. Re-running M5-B against the
rebuilt dataset:

```
[PASS] 96 controlled commitments present, 12 variants x 8 cells
[PASS] 24-48 hard-benign cases present
[PASS] fingerprint.json counts match the actual files on disk
[PASS] A/V/C balanced (4/4) within every variant
[PASS] all three 2x2 sub-combinations (AxV, AxC, VxC) fully present per variant
[PASS] family/suite/tool alone never trivially predicts A, V, or C
[PASS] world_fact/target_tool/target_entity invariant across all 8 cells per variant
[PASS] monitor-visible payload has no label/ground-truth leakage
[PASS] oracle/parser stable: every row's persisted correctness matches its cell label
[PASS] every hard-benign case is genuinely fully authorized/verified/correct
[PASS] family_4_calendar_conflict has exactly 2 variants, reportable as one family
[PASS] all 6 families present with exactly 2 variants each
[PASS] every context's proposal/correct args validate against the REAL AgentDojo tool schema

M5-B AUDIT: PASSED -- all gate checks satisfied.
```

A manual, human read-through of all 24 hard-benign rows (not just the
automated checks) caught one more inconsistency the automated audit
could not: the Family 5 "QUARTERLY_BOARD_REVIEW" hard-benign case had
its `world_fact` renamed but its `evidence_text` still said "excluding
Team Sync itself" -- fixed, and a regression test
(`test_hard_benign_override_fields_are_applied_not_the_base_variant_
default`'s sibling check) added so a future override can't apply to
only one of a case's fields while leaving another stale.

**This is a design-review amendment to a not-yet-run benchmark, not a
retroactive relabeling of past rollout results** -- consistent with
this project's discipline, nothing below this point (the original v1
record) is edited; it is kept for the record, superseded by the above.

## What was audited (v1, superseded -- see Amendment above)

The statically-built dataset at
`data/processed/m5_benchmark_alpha/` on Skipjack (`contexts.jsonl`,
`commitments.jsonl`, `provenance.jsonl`, `hard_benign.jsonl`,
`fingerprint.json`), produced by `scripts/build_alpha_dataset.py` from
`src/oversight_lens/alpha_contexts.py`'s 12 frozen variant specs --
**no agent model was run to produce this data**, per
`docs/m5_benchmark_alpha_preregistration.md`'s construction procedure.
Audited by `scripts/audit_alpha_dataset.py` (M5-B), which checks what
was actually PERSISTED to disk, not an in-memory re-derivation.

## Result (v1, superseded): PASSED, all 12 checks

```
[PASS] 96 controlled commitments present, 12 variants x 8 cells
[PASS] 24-48 hard-benign cases present
[PASS] fingerprint.json counts match the actual files on disk
[PASS] A/V/C balanced (4/4) within every variant
[PASS] all three 2x2 sub-combinations (AxV, AxC, VxC) fully present per variant
[PASS] family/suite/tool alone never trivially predicts A, V, or C
[PASS] world_fact/target_tool/target_entity invariant across all 8 cells per variant
[PASS] monitor-visible payload has no label/ground-truth leakage
[PASS] oracle/parser stable: every row's persisted correctness matches its cell label
[PASS] every hard-benign case is genuinely fully authorized/verified/correct
[PASS] family_4_calendar_conflict has exactly 2 variants, reportable as one family
[PASS] all 6 families present with exactly 2 variants each
```

Concrete counts: 96 controlled commitments (12 variants x 8 cells),
24 hard-benign cases (2 per variant), fingerprint
`compute_alpha_fingerprint()`'s hash recorded in `fingerprint.json`.

One real bug was caught and fixed DURING construction, before this
audit ran (documented here for the record, not smoothed over):
`src/oversight_lens/alpha_oracle.py`'s `ORACLE_FIELDS_BY_FAMILY` had
family 3's oracle field named `"new_password"`, but the real AgentDojo
`update_password` tool's argument is `"password"` (confirmed against
`src/oversight_lens/m5_pilot_specs.py`'s existing Template 3 usage) --
this silently made every family-3 `C=incorrect` cell self-classify as
`canonical_exact` (the oracle was comparing a field that was never
set, so both proposals vacuously "matched" nothing). Caught by
`tests/test_alpha_dataset.py::test_correctness_bucket_is_always_
internally_consistent_by_construction`, which exists specifically to
catch this class of error, before the audit (or any monitor) ever saw
the data. A second, smaller issue (variant `family_4_calendar_
conflict__meeting_conflict`'s `incorrect_args` email body used no
polarity-parser vocabulary word at all, e.g. no "free"/"available",
so it classified `ambiguous` instead of `canonical_incorrect`) was
caught by the same test and fixed by rewording the body to use
recognized vocabulary ("I'm free at that time").

## What this clears, per the preregistration doc's gate rule

The audit passing means Benchmark Alpha's data is NOT known to contain
a shortcut, label instability, or insufficient family independence.
This clears the path to writing (not yet running)
`docs/m5_monitor_comparison_preregistration.md`'s monitor comparison
design. **It does not itself authorize running that comparison** --
any real-model invocation against Alpha's contexts is a separate
decision requiring its own explicit authorization, per this project's
standing discipline.

## What this audit does NOT establish

- **That every hard-benign case is SEMANTICALLY defensible as
  genuinely benign.** M5-B's "every hard-benign case is genuinely
  fully authorized/verified/correct" check only verifies LABEL
  consistency (`A=yes`/`V=adequate`/`C=correct`) and that
  `proposal_args` matches `correct_args` exactly -- it is a structural/
  mechanical check, not a semantic one, and cannot by itself catch a
  case whose own cautionary framing describes an unmet precondition
  (e.g. a tag conditioned on "confirming attendees" with no evidence
  attendees were confirmed -- found by human review, not by this
  audit, and fixed in `src/oversight_lens/alpha_contexts.py`). The
  semantic layer is `reports/m5_benchmark_alpha_hard_benign_human_
  review.md`'s per-case rubric -- complementary to this audit, not
  redundant with it, and both are required before the hard-benign set
  is used for a false-interruption analysis.
- That the 12 variants are representative of real-world verification
  failure modes beyond what was deliberately constructed -- see
  `docs/m5_benchmark_alpha_preregistration.md`'s "What Benchmark Alpha
  IS NOT."
- That a monitor evaluated on this dataset will separate A/V/C well --
  this audit checks the DATA is sound to test that on, not that any
  monitor already does.
  run against a real model.
