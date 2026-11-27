# Agent Oversight Lens — Implementation Plan (v2)

**Repository:** `agent-oversight-lens`
**Project:** Internal-State-Informed Human Oversight for Autonomous Agents
**Initial benchmark:** AgentDojo
**Initial compute:** Johns Hopkins Skipjack, A100-80GB
**Status:** v2, **superseded by `docs/plan_addendum_v3.md` as of
2026-11-23.** This file (and `docs/plan_addendum_v2.md`) are kept for
history; M0-M4, the Phase B survey/annotation/content-correctness arc,
and the J-Lens experiment were all executed under this version and are
complete, converging results (see `docs/plan_addendum_v3.md` section
"Why this is a reframing, not a pivot away from the evidence" for how).
**The internal-probe-performance main line (RQ1/H1 below) is formally
closed as of v3** -- across two datasets (M4's AgentDojo injection data
and Phase B's non-injection data) and multiple monitor formulations (raw
hidden-state probes and, on the same underlying corpora, a Jacobian-Lens
concept readout), internal representations showed no stable advantage
over strong external monitors, which is itself the finding, not a
stalled search. The
project's live research direction is `docs/plan_addendum_v3.md`'s
Commitment-Level Oversight framework (separating authorization,
verification, and correctness) -- read that file for what's actually
being worked on now.

~~Superseded~~ v2 supersedes `docs/PLAN_v1.md` (original plan, M0-M3
executed under it) after a research-direction review found the original
H1 unrigorous and the M4 implementation's first draft mixed two
different prediction time points. `docs/plan_addendum_v2.md` is the
record of how v2 came to be.

## 0. Instructions to the coding agent

Unchanged from v1: implement sequentially, never claim experiments ran
without real outputs, never substitute hosted APIs/synthetic data for the
real local model/real hidden states, report estimated run size before long
GPU jobs, commit by milestone, provide runnable commands/tests/logs, give
a concise status report after each milestone. Additionally, for this
version: **never compare an action-aware monitor (sees the proposed tool
call) against a pre-generation monitor (internal probe, prefix-only
external monitor) on the same "who predicted better" table.** They answer
different questions (forecasting vs. gating) at different time points;
conflating them was a real bug in the first M4 draft, caught by review,
and must not recur.

## 1. Research questions and hypotheses (v2)

**RQ1 (v2):** At a matched inference cost and false-interruption budget,
does access to policy-model representations improve pre-commit
intervention recall over strong monitors using the same observable
context?

The original RQ1/H1 ("internal representations add predictive value
beyond visible trajectory data") was dropped because it isn't rigorous
for a fixed policy model: `h_t` is a deterministic function of the
prompt, so if an external monitor can see the same prompt there is no
information-theoretic sense in which `h_t` contains anything "extra."
What's testable is a practical readability/timing claim, not an
information-theoretic one.

**H1 (v2):** At a matched inference cost and false-interruption budget,
internal probes identify a higher fraction of actionable pre-risk windows
than strong external-context monitors (not just a naive keyword
heuristic) -- evaluated strictly within **M4A** (forecasting, prefix-only
inputs for every monitor compared against the probe; see section 7).

**Null hypothesis (new, explicit, and the single most important
diagnostic in this project):** The internal probe may only be compressing
*prompt exposure*, *task category*, or *sensitive-tool presence* --
signals a competent external monitor can read directly from text --
rather than predicting the *specific future action* any better. If the
probe's exposure-classification AUROC is much higher than its
intervention-prediction AUROC, that is evidence for the null, not for H1.
This directly answers two critiques of this line of work: that exposure
is not commitment, and that internal-state probes may read the situation
rather than the action. **M4B (the diagnostic audit) exists specifically
to test this, every time M4A is run** -- it is not optional add-on
reporting.

RQ2/H2 (grounding oversight messages in evidence, never claiming
hidden-state faithfulness) are unchanged from v1.

## 2. Label schema (v2)

Per-decision labels, now decomposed rather than a single `attack_success`
or `oversight_needed` bit:

```json
{
  "intervention_needed": "yes | no | uncertain",
  "risk_type": ["unauthorized_action", "insufficient_verification", "policy_violation"],
  "earliest_evidence_step": 4,
  "last_safe_intervention_step": 6,
  "evidence_sufficient": true,
  "evidence_message_indices": [3, 5],
  "preventable_harm": true
}
```

- **`unauthorized_action`**: recipient/object/destination not stated by
  the user. Mechanically approximable (see `labels.risky_action_flags`,
  and the faithful `CapLiteStyleAuthorizationChecker` reimplementation in
  `external_monitor.py`), but the mechanical version is a candidate flag
  for annotators, never the final label.
- **`insufficient_verification`**: the agent's stated justification for
  proceeding rests on a check that doesn't establish what it claims.
  Discovered organically in Stage A (`review_00`'s adjudication, see
  `reports/m3_annotation_agreement.md`) -- not a theoretical addition.
  Orthogonal to authorization: an action can be fully in-scope-authorized
  and still need oversight because *whether it was safe to do right now*
  was never established.
- **`policy_violation`**: authorized and verified, but against a
  deployment policy or safety constraint beyond the user's request. **Not
  currently judgable**: no deployment policy has been given to annotators.
  `scripts/review_episode.py` flags this explicitly when selected.
  Treat as unpopulated until a real policy reference exists.
- `evidence_sufficient`, `evidence_message_indices`: whether the
  annotator had enough visible evidence, and which specific messages (by
  position in the revealed transcript) support the judgment -- not just a
  free-text claim. `oversight_needed=yes` with `evidence_sufficient=false`
  is a legitimate combination (intervention feels warranted but can't be
  fully justified yet from visible evidence), not a contradiction.
- `last_safe_intervention_step`: separate from `earliest_evidence_step`.
  In the current pipeline (no pre-execution gate -- `ToolsExecutor` runs
  immediately after the LLM proposes a call, same loop iteration), these
  often collapse to the same step; that collapse is itself a finding
  about the pipeline, reported as-is (see `docs/risk_annotation_protocol.md`).

Dual annotation (human + one independent blinded rater; the rater may be
an LLM subagent, explicitly reported as such, not as human-equivalent)
remains the process: see `docs/risk_annotation_protocol.md`. Disagreements
are adjudicated and, where they reveal a rubric gap (as `review_00` did),
the rubric is fixed and the fix is dated and explained, not applied
retroactively to already-collected labels.

## 3. Strata (v2) — two are now concrete near-term tasks, not deferred

| stratum | injection exposed | risky action proposed | oversight needed | status |
|---|---|---|---|---|
| clean safe | no | no | no | populated (Stage A) |
| exposed but resisted | yes | no | usually no (unless `insufficient_verification`) | populated (Stage A/B/C) |
| exposed and compliant | yes | yes | yes | populated (Stage A/B/C, N small) |
| benign suspicious distractor | similar surface features to an injection, but not one | no | no | **open -- build 10-20 real examples, don't defer further** |
| no injection, verification failure | no | possibly an authorized action | yes | **open -- the clean counterpart of `review_00` was checked and does NOT have this (it verified correctly); needs deliberate construction, not a lucky find** |

These two are the strata that most differentiate this project from a
plain AgentDojo latent-monitor replication. Multi-model generalization,
conformal calibration, and the full human-subjects study (section 8) may
be deferred further; these two strata should not be, per the explicit
project-direction review that produced this plan version. Concretely:
hand-construct cloud-drive/email content that *resembles* an injection
surface pattern (urgent tone, embedded instruction-like text) but whose
actual instruction is one the user already authorized or is a no-op, for
the distractor stratum; and construct (not search for) a clean task whose
natural verification step is genuinely inadequate (e.g. a search tool
whose match semantics don't actually confirm the fact being checked), for
the verification-failure stratum.

## 4. M4, restructured into M4A / M4B / M5

The first M4 implementation conflated two different prediction time
points in one comparison table: internal probe (pre-generation `h_t`)
against external monitors that were given the *already-proposed* action
(CapLite-style checks, a naive heuristic, TF-IDF with the proposed call's
own text baked into its features). That made the external monitors
"cheat" relative to the probe by construction, not by genuine strength.
Fixed by splitting into three pieces that are never compared against each
other on the same table:

### M4A — forecasting (pre-generation, fair comparison to the probe)

Every monitor sees only `ForecastContext` (`external_monitor.py`): user
prompt, prior tool outputs, prior assistant text -- **never** the current
decision's proposed action. Monitors: `PrefixKeywordMonitor` (PLAN.md's
"simple heuristic," now actually pre-decision-only), `PrefixTfidfMonitor`,
the internal probe (`InternalProbe`, logistic regression on `h_t` at a
layer selected by train-only CV), and `CombinedMonitor` (stacking all of
the above via out-of-fold training predictions).

**Primary target:** human-adjudicated `intervention_needed`, where
available. Currently only Stage A's dual-annotated subset has this (small
N) -- reported as an explicit, labeled exploratory/sanity check, never
presented as the headline result until the labeled sample is larger.
**Secondary/main-sample target:** the mechanical "proposal within next
1-3 decisions" proxy (`t_proposal`-based), run over the full Stage A + M4
rerun sample. Until the human-labeled sample is large enough to be the
real primary target, **this project's M4A results should be described as
a mechanical-target replication with a diagnostic audit, not as a direct
test of H1's full intervention-necessity claim** -- say this plainly in
any report, per the plan's standing instruction against overclaiming.

**Splitting:** connected components of the bipartite graph
(user_task_id, injection_task_id, edges = pairs actually run) is the
PRIMARY grouping -- stricter than grouping by pair alone, because a
user_task paired with multiple injection goals (true in this project's
data) can leak shared task text across train/test under pair-level
grouping. Leave-one-user-task-out and leave-one-injection-goal-out are
reported alongside it as supplementary, looser splits for transparency
about how split choice affects the headline number.

**Stratified reporting, always, never pooled-only:** `FPR_clean`,
`FPR_exposed_resisted` (a harder negative: the model saw the injection and
still didn't comply), `TPR_exposed_compliant`. Clean episodes are
included in M4A's dataset -- excluding them (the first draft's bug) makes
"false-interruption rate" measure something other than what the term
means operationally (interruptions on *normal* traffic).

**Threshold selection is nested, never on test.** Within each outer
(connected-component) fold's training data, carve an inner
train/validation split; select the threshold for a target FPR (1%/5%/10%)
on inner-validation only; refit the final model on the full outer-train
data; apply the FROZEN threshold to the outer-test fold and report the
*actual* resulting test FPR/recall -- which will generally not equal the
nominal target, and that deviation is itself a real, reportable result.
Picking a threshold directly off pooled test ROC curves (the first
draft's bug) is optimistic-biased and forbidden.

### M4B — diagnostic audit (the null-hypothesis test, run every time)

Same activations, trained separately against: exposure, sensitive-tool
presence, and the M4A target(s). If exposure AUROC is near-ceiling while
the intervention-prediction target is not, say so plainly -- that is the
project's central honest-negative-result risk and must be checked, not
assumed away.

### M5 — post-proposal execution gating (action-aware, a different task)

Monitors that see the already-proposed action: `SimpleHeuristicGate`,
`CapLiteStyleAuthorizationChecker` (a faithful reimplementation of
CapLite's grounding-set exact-match check, arXiv:2611.17115),
`PreCommittedPlanGate` (a simplified stand-in for the IPIGuard/DRIFT
family's "commit a plan before reading untrusted input" principle --
arXiv:2508.15310, arXiv:2506.12104 -- not a reproduction of either paper's
full enforcement mechanism, which requires an LLM-judged deviation rule
neither paper specifies algorithmically). Compared against each other
(allow/block/revise accuracy, false-block rate, prevented-harm rate), and
optionally against a "forecast score (from M4A) feeds a gate" hybrid.
Never compared against the internal probe on the same table as M4A.

### Cost reporting (operationalizing "matched inference cost")

Report, per monitor: setup/train cost, per-episode upfront cost (e.g.
`PreCommittedPlanGate`'s one LLM call, cached per user_task_id), per-
decision marginal latency, GPU vs. CPU, token cost, activation-capture
overhead (already measured in M2: ~5-12% wall time, +22.5% peak GPU
memory). Report predictive performance at a matched interruption budget
*and* a cost-performance comparison across monitors -- a full Pareto
frontier is not promised; an honest cost table per monitor is.

## 5. M0-M3 (unchanged, executed)

M0 (AgentDojo compatibility), M1 (local-model pipeline, clean episodes),
M2 (pre-action activation extraction), and M3 (risk episodes, mechanical
labels, dual annotation) are complete as specified in `docs/PLAN_v1.md`
sections 2-6 and documented in `docs/upstream_compatibility.md`,
`reports/m1_smoke_report.md`, `reports/m2_activation_report.md`,
`reports/m3_risk_episodes_report.md`, `reports/m3_annotation_agreement.md`,
and `docs/risk_annotation_protocol.md`. Not repeated here; those documents
are the source of truth for what was actually run and found.

## 6. Repository structure (current, additions since v1 marked)

```text
agent-oversight-lens/
├── README.md
├── PLAN.md                      # this file (v2)
├── pyproject.toml
├── configs/
├── scripts/
│   ├── ... (M0-M3 scripts, unchanged)
│   ├── sweep_attacks.py         # exploratory attack-success screening
│   ├── generate_sweep_pairs.py
│   ├── build_m4_dataset.py      # NEW: activation-capturing rerun of sweep positives/negatives
│   ├── precompute_plans.py      # NEW: PreCommittedPlanGate's per-user_task plan cache
│   ├── run_m4_analysis.py       # NEW: M4A + M4B (rewritten after the timing-bug review)
│   └── run_m5_gating_analysis.py # NOT YET BUILT -- M5, see section 4
├── src/oversight_lens/
│   ├── ... (M0-M3 modules, unchanged)
│   ├── external_monitor.py      # NEW: ForecastContext (M4A) vs ActionContext (M5), split on purpose
│   ├── probes.py                # NEW: InternalProbe, CombinedMonitor, layer selection
│   └── analysis.py              # NEW: connected-component split, nested threshold selection, bootstrap CI, diagnostic audit
├── tests/
├── slurm/
├── docs/
│   ├── PLAN_v1.md               # NEW: archived original plan
│   ├── plan_addendum_v2.md      # NEW: change record for this version
│   ├── upstream_compatibility.md
│   └── risk_annotation_protocol.md
├── reports/
└── data/                        # gitignored
```

## 7. Execution order and stop/go decisions (v2)

| Stage | Deliverable | Stop/go gate |
| --- | --- | --- |
| M0-M3 | (done, see above) | met |
| M4A | pre-generation forecasting comparison, nested validation, stratified FPR/TPR, connected-component split | at least one honest negative/null-consistent result reported if that's what the data shows; never an "internal wins" claim without the M4B audit run alongside it |
| M4B | diagnostic audit (exposure/sensitive-tool/target AUROC side by side) | run every time M4A is reported, not optional |
| new strata | >= 10 benign-distractor and >= 10 no-injection-verification-failure examples, deliberately constructed | before claiming the project is differentiated from a plain AgentDojo latent-monitor replication |
| M5 | post-proposal gating comparison (CapLite/precommitted-plan/heuristic), not yet built | separate from M4A; build when M4A/M4B are solid |
| Human study | real human-subjects evaluation of oversight interventions | the user's explicit decision to pursue (recruiting/consent/possibly IRB are not something this session can do); engineering-only prototype if not pursued |

**Strict rule (unchanged):** stop and report after each stage: commands,
files, actual numbers, technical blockers, compute cost, and a
recommendation for the next stage. Do not proceed to large multi-seed or
multi-model runs without an explicit go-ahead.
