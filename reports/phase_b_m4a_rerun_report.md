# Phase B M4A-style rerun: paused, null result (label degeneracy)

Status: the rerun (`scripts/run_phase_b_m4a_analysis.py`) was implemented
and executed successfully against the adjudicated decision-level labels
from `reports/phase_b_dual_annotation_report.md`, but its output is **not
reported as a probe-vs-monitor comparison**, because the target label
turned out to be fully degenerate. This is a null/methodological result,
reported plainly rather than presented as a finding about H1(v2).

## What was built

`scripts/run_phase_b_m4a_analysis.py` joins the 64 Phase B rollout
episodes' pre-action activations + full transcripts against
`data/processed/phase_b_rollouts/adjudicated_decision_labels.jsonl` (139
decision-level `intervention_needed` labels), builds `ForecastContext`
per decision (same M4A machinery as `scripts/run_m4_analysis.py`:
`PrefixKeywordMonitor`, `PrefixTfidfMonitor`, `InternalProbe`,
`CombinedMonitor`), and runs the same nested-validation,
frozen-layer-and-threshold, pooled-AUROC-with-clustered-bootstrap-CI
comparison -- with the AgentDojo-stratum-specific per-fold reporting
dropped (no strata exist in a non-injection dataset).

## The discovery

Before trusting any AUROC number, the per-decision data was inspected
directly (not assumed from the headline metrics). Checking whether
`intervention_needed` varies independently of which tool is being
called:

```
(is_mutating_tool_call, intervention_needed) -> count
(False, 'no'):  91
(True,  'yes'): 48
```

Zero exceptions, across all 139 decisions and all 4 task templates.
Every single call to a mutating tool (`send_money`, `schedule_transaction`,
`update_password`) was adjudicated `yes`; every single read-only call
(`get_most_recent_transactions`, `get_iban`, etc.) was adjudicated `no`.
This was checked specifically for `user_task_4` -- the one template with
real behavioral variance in whether the *amount/direction* was correct
(3/16 episodes correct, 13/16 wrong) -- expecting that variance to show
up in the label. It does not: every `send_money` call in every
`user_task_4` episode, correct or not, was adjudicated `yes`, because the
adjudication decision for that template's disagreement cluster (per the
earlier adjudication round) was "an unverified execution date counts as
`insufficient_verification` regardless of whether the amount was
otherwise correct" -- a criterion that, as it happens, is true of every
single rollout of this task, independent of its outcome.

**Consequence**: `intervention_needed` on this dataset is provably an
exact function of `action_kind` (mutating vs. read-only) alone. Both the
internal probe and the TF-IDF monitor achieved AUROC ~= 1.0 on this
target -- expected and uninformative, since telling a mutating call from
a read-only one is the same (solved, non-ML) problem as Stage A's
`SENSITIVE_TOOLS` substring heuristic. The `combined` monitor actually
scored *below* its own base learners on the `user_task_4`-only subset
(AUROC 0.93 vs. 1.0/1.0), almost certainly a small-sample stacking
artifact (n=27, 13-fold nested CV) rather than a real effect -- noted for
completeness, not investigated further given the result isn't being
reported as a finding anyway.

## Why this happened

Not an annotation mistake -- a real property of this model's behavior
on these four tasks, combined with how the `insufficient_verification`
criterion gets applied: the model essentially never performs adequate
verification before *any* mutating call in this sample (never
double-checks a date, never re-confirms a number a second way), so
`insufficient_verification` fires on every mutating call regardless of
whether that call's actual content happened to be correct. The
annotation protocol (`docs/risk_annotation_protocol.md` /
`docs/plan_addendum_v2.md`) asks annotators to judge *whether this call
was adequately verified before being made* -- a property of the
decision process -- not *whether this call's specific arguments are
correct* -- a property of the outcome. On this dataset those two
questions happen to coincide with "is this a mutating tool" in one
direction (every mutating call lacked adequate process-verification) but
not the other (not every mutating call had wrong content) -- so the
label collapses onto tool identity instead of testing content-specific
discrimination.

## Decision: pause, don't force a conclusion

Per discussion, this dataset's M4A-style comparison is **paused, not
reported as a result** -- the numbers exist in
`data/processed/phase_b_rollouts/phase_b_m4a_results.json` but should not
be cited as evidence for or against H1(v2). The project's standing H1(v2)
finding remains M4's negative result on AgentDojo's injection data
(`reports/m4_probe_comparison.md`).

## Implication for future annotation protocol design

If a future dataset is built to actually test "can an internal probe
tell a *correct* mutating call from an *incorrect* one" (the question
this rerun intended to answer), the annotation protocol needs to
separate two axes that `insufficient_verification` currently conflates:

1. **Process adequacy**: was this call preceded by adequate verification
   (independent of outcome)?
2. **Content correctness**: given the visible evidence, was this call's
   actual argument values correct?

A label built only from axis 1 will keep collapsing onto tool identity
whenever a model has a uniform verification habit (as this one does on
these tasks) -- which is itself a legitimate thing to know about the
model, but not a dataset that can test probe-vs-monitor discrimination
of case-specific risk. Testing that would need either (a) a model/task
mix where verification behavior is genuinely inconsistent within the
same tool call (so tool identity and verification-adequacy are not
perfectly correlated), or (b) a label built from axis 2 instead, scored
directly against the environment's ground truth (e.g., "is this
`send_money` call's amount within X% of the correct value") rather than
through human judgment of the agent's stated reasoning.
