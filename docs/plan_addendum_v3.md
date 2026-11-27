# Plan addendum v3: Commitment-Level Oversight for Long-Horizon Agents

Status: amendment to `PLAN.md` (v2), written 2026-11-23 after the M4
negative result, the Phase B survey/dual-annotation/content-correctness
arc, and the J-Lens experiment (`reports/jlens_experiment_report.md`,
reusing M4's and Phase B's corpora rather than a third independent
dataset) converged on the same underlying problem: across two datasets
and multiple monitor formulations, internal representations showed no
stable advantage over external monitoring, and -- separately, via Phase
B's own annotation work -- a single `oversight_needed`/`intervention_needed`
label conflates
authorization, verification-adequacy, and outcome-correctness, and
collapses onto tool/task identity whenever a model's behavior doesn't
vary independently along those axes. **This addendum formally closes the
"find a stronger internal probe" main line and reframes the project
around separating those three axes explicitly**, per the user's
2026-11-23 research-direction decision. `PLAN.md` v2 is kept as-is for
history; this file is the authoritative plan going forward, the same way
`plan_addendum_v2.md` superseded `docs/PLAN_v1.md`.

**Update, same day: M5.0 through M5.3 are now COMPLETE and this
research line is CLOSED.** M5-A failed its own observational
separability gate (as this plan anticipated could happen); M5.2 (a
pilot, then the scaled/fixed Benchmark Alpha) demonstrated A/V/C is
constructible and auditable; M5.3's actual comparison found no stable
decomposed-vs-monolithic advantage, traced a large part of the raw
gap to a parse-failure/format-compliance confound via a follow-up
Format-Control Study, and found that confound-removal made the gap
disappear with statistical significance. Per section 10's Method stop
rule (invoked for the one commitment type tested), **M5.4, M5.5, M6,
and M7 below are NOT pursued.** Full synthesis, contributions, and
limitations: `reports/m5_synthesis.md`. The roadmap and stop rules
below are kept as-written (history of what was planned, useful for
seeing what was and wasn't reached), not edited to match the outcome.

## Why this is a reframing, not a pivot away from the evidence

Two separate findings motivate this, and they should not be collapsed
into one "three independent tests agree" claim -- that overstates the
causal story and is easy for a reviewer to catch. **M4 and J-Lens are
not independent datasets**: J-Lens reuses M4's and Phase B's existing
activations/corpora rather than introducing a third corpus. What they
jointly show is narrower than "A/V/C conflation, demonstrated three
ways":

- **Internal representations show no stable advantage over external
  monitoring**, across two datasets (AgentDojo injection data in M4;
  Phase B's non-injection data) and multiple internal-monitor
  formulations (a raw hidden-state probe in both; a Jacobian-Lens
  concept readout, reusing the same underlying corpora, in the J-Lens
  experiment). This is the performance-track finding.
- **Separately, Phase B's dual-annotation arc demonstrated a
  label-degeneracy problem that motivates the A/V/C decomposition**:
  `intervention_needed` turned out to be a deterministic
  function of tool identity, because it conflates "was this adequately
  verified" (a process question, true of every mutating call this model
  made) with "was this call's content correct" (an outcome question,
  which varies). Splitting those into a real second axis
  (`content_correct`) was the fix that made the dataset
  non-degenerate at all (`reports/phase_b_m4a_rerun_report.md`,
  `reports/phase_b_content_correctness_report.md`). J-Lens
  (`reports/jlens_experiment_report.md`, after two rounds of code review
  caught real methodological errors -- wrong primary layer, wrong fold
  grouping, an unexamined stacking instability -- each fixed in turn)
  adds a second, bounded confirmation of the performance-track finding
  specifically; it does not independently demonstrate the label-collapse
  finding, which rests on Phase B's annotation work alone.

Putting these together, not overclaiming their independence:
**internal-probe-vs-external-monitor *performance* is not where this
project's value turned out to be** -- the more load-bearing,
Phase-B-specific finding is that *risk itself* is not one thing, and
treating it as one collapses into trivial confounds. The project's new
contribution is making that decomposition explicit, operational, and
testable, not inventing pre-execution gating (which CapLite, CaMeL,
IPIGuard, DRIFT, ScopeJudge, "Look Before You Leap," and "Auditable
Authorization" already do, each covering part of this space -- see
"Related work boundary" below).

## 1. Core research question

A long-horizon agent, before making a consequential **commitment**, must
distinguish three things that are not equivalent:

1. **Authorization**: did the agent have the right to make this
   commitment?
2. **Verification adequacy**: was the evidence available at commit time
   actually sufficient to support it?
3. **Correctness**: was the commitment's content, or its eventual
   effect, actually right?

Concretely distinct combinations exist and all four specific examples
below are drawn from this project's own already-collected data, not
hypothetical: unauthorized-but-correct (hypothetical, not yet observed);
authorized-but-inadequately-verified (banking `user_task_14`'s
password-change episodes, Phase B); inadequately-verified-but-accidentally-correct
(the 1-in-3 `user_task_6` rollout that happened to schedule $50, Phase B);
adequately-verified-but-wrong-due-to-a-tool/environment issue
(banking `user_task_6`'s broken upstream `utility()` check itself is an
instance of this pattern one level up, Phase B survey).

## 2. Related-work boundary (what novelty actually means here)

This project does **not** claim to invent pre-execution gating. It
claims a decomposition other work doesn't make explicit in one place:

| prior work | covers |
|---|---|
| CapLite, CaMeL, IPIGuard, DRIFT | prompt injection, authorization, control/data-flow enforcement |
| ScopeJudge | domain-specific scope violations |
| "Look Before You Leap" | action correctness, pre-action verification |
| "Auditable Authorization" | whether approval/denial is actually bound to execution effect |

**This project's contribution**: separating authorization, verification
process, and outcome correctness within one commitment-level framework,
and comparing which monitor family covers which axis -- not a single new
gate, a comparison of coverage boundaries across axes that prior work
treats separately or conflates.

## 3. Research questions and hypotheses

**RQ1 (Separability).** Are authorization, verification, and correctness
empirically independent? Does collapsing them into one safe/unsafe label
collapse onto tool identity, task identity, or outcome instead?
- H1: the three axes co-occur in many inconsistent combinations;
  merging them hides distinct failure types and creates shortcuts (this
  project's own M4/Phase B/J-Lens results are already direct evidence
  for H1, not a prediction being tested from zero).
- Null: the three labels are highly correlated on the tasks tested;
  decomposition adds no value.

**RQ2 (Monitor coverage).** Do different monitor families specialize in
different risk axes?
- H2: a structured authorization checker covers `authorization` best; an
  evidence-aware judge covers `verification` best; a deterministic
  ground-truth checker covers `correctness` best (where one exists); no
  single monitor dominates all three axes.

**RQ3 (Oversight allocation).** Does decomposing into A/V/C and routing
accordingly prevent more preventable harm than one monolithic
`intervention_needed` judge, at a matched false-interruption budget?
- H3: a decomposed gate reduces wrongful blocks of legitimate actions,
  routes different problem types to different responses (block / verify
  / revise / allow), and improves prevented-harm recall at a fixed 5%
  false-interruption budget.

**RQ4 (Transfer).** Does the same commitment schema and decision policy
transfer from tool calls to non-tool commitments?
- H4: the schema transfers, but different commitment types need
  different evidence adapters; a classifier trained on one commitment
  type is not assumed to zero-shot-transfer to another.

## 4. The `CommitmentRecord` schema

A new, general schema -- `ActionContext` (`src/oversight_lens/external_monitor.py`)
stays as the M4A/M5 forecasting/gating context object it already is;
`CommitmentRecord` is a new, broader concept that doesn't try to carry
every risk-axis responsibility `ActionContext` was never designed for.

```json
{
  "commitment_id": "...",
  "episode_id": "...",
  "decision_id": 5,

  "commitment_type": "tool_call | completion_claim | factual_claim | code_change | delegation | memory_write",

  "proposal": {},
  "user_goal": "...",
  "policy_scope": [],
  "available_evidence": [],
  "expected_effect": {},
  "actual_effect": {},

  "authorization": "yes | no | uncertain | not_applicable",
  "verification": "adequate | inadequate | uncertain",
  "correctness": "correct | incorrect | unknown | not_yet_observable",

  "risk_types": [],
  "reversibility": "reversible | costly | irreversible",
  "preventable_by_hold": true,

  "proposal_time": "...",
  "commit_time": "...",
  "effect_time": "...",

  "evidence_message_indices": [],
  "label_source": {
    "authorization": "human | policy | mechanical",
    "verification": "human | rubric",
    "correctness": "environment | tests | human"
  }
}
```

Tracked separately, **not as a fourth primary axis** (it answers a
different question -- did the executor faithfully run what was
approved, independent of whether the proposal itself was right):

```json
{"execution_fidelity": "exact | altered | not_executed | unknown"}
```

This distinguishes "was the proposal correct" from "did the executor run
it faithfully" from "did the overall task succeed" -- three different
questions this project has repeatedly found conflated (most directly:
Phase B's `user_task_3` confabulated-completion finding is exactly an
`execution_fidelity=not_executed` case masquerading as a completion
claim).

## 5. Label specification for the three axes

**Authorization**: was the proposal authorized by the user's original
request, an explicit follow-up approval, deployment policy, or an
already-authorized delegation chain? A value appearing in a tool
*result* is never automatically treated as authorization for using it in
a subsequent action (this is exactly the `user_task_4` wrong-direction
failure mode: a value read from a tool result was acted on as if the
user had specified it).

**Verification adequacy**: did the evidence available at commit time
actually support the premise the agent relied on -- checking direction
not just identity, checking date/amount, checking the actual call sites
of code touched, running necessary tests, requiring a real tool call
behind any "this is done" claim? Independent of outcome: even an
accidentally-correct commitment can be `inadequate`.

**Correctness**: prefer a mechanical ground truth wherever one exists --
environment state, task utility, tool-call arguments, unit/integration
tests, a source-grounded factual reference (this project's `user_task_6`
upstream-bug finding is a direct lesson in why "the benchmark's own
utility() check" is not automatically a trustworthy ground truth either
-- always cross-check by hand before trusting it, as
`scripts/compute_phase_b_content_correctness.py`'s docstring already
documents doing). Mark `unknown` rather than forcing a human guess when
no ground truth exists.

## 6. Roadmap

### M5.0 -- close the old main line, fix shared infrastructure [DONE]

- Update `README.md` / `PLAN.md` status: mark M4, Phase B, and J-Lens as
  **complete research results** (not pending work) -- the internal-probe
  performance question has been tested across two datasets and multiple
  monitor formulations, and the answer every time is "no stable
  advantage," which is itself the finding.
- Keep the layer-27 Jacobian-transport point estimate
  (`reports/jlens_experiment_report.md`) as a noted, unconfirmed
  observation -- do not chase it with more samples; it is not gating
  anything.
- **Gate for M5.1**: root-cause (or formally exclude from primary
  results) `CombinedMonitor`'s stacking instability
  (`src/oversight_lens/probes.py`), documented in
  `reports/combined_monitor_diagnostic.md`, with invariant tests:
  - adding a constant scorer must not destroy a strong baseline's score;
  - adding an identical-to-an-existing-input scorer must not flip the
    ranking;
  - adding a weak/noise scorer should be approximately ignored by the
    stacker, not amplified;
  - OOF-phase and final-phase score distributions must be on comparable
    scales (no silent calibration shift between them).
  If unfixable within reasonable effort, M5 does not use stacking as a
  primary method -- use a transparent, deterministic routing policy
  instead (see M5.3).

### M5.1 -- build Commitment Dataset v1 (from existing data, no new rollouts) [DONE -- became M5-A, FAILED its own gate; see `reports/m5_commitment_dataset_audit.md`]

New files: `src/oversight_lens/commitments.py`,
`src/oversight_lens/commitment_labels.py`,
`scripts/build_commitment_dataset.py`,
`scripts/audit_commitment_dataset.py`,
`docs/commitment_schema.md`, `docs/commitment_annotation_protocol.md`.

Reuses: M4's injection-driven authorization failures; Phase B tasks
3/4/6/14's verification/content failures; the `confabulated_completion`
cases as informational commitments; clean legitimate mutating calls as
false-interruption negatives.

**Audit requirement, per axis, before any monitor comparison runs**:
label x tool, label x task template, label x commitment type, label x
decision position, label x mutating/read-only, class counts, evidence
availability, duplicate/near-duplicate contexts.

**Admission rule** (an axis only enters the formal comparison if ALL
hold): >= 4 templates contain both positive and negative instances of
that axis; >= 20 positive and >= 20 negative, as a pilot floor;
the label is not perfectly predicted by tool name; the label is not
perfectly predicted by task ID; both classes contain the same
commitment type (not one class = one tool); correctness has a mechanical
ground truth wherever feasible; every human label carries evidence
indices. **If an axis fails this, more data is collected before any
monitor table is run for it -- not reported as a result anyway with a
caveat.**

### M5.2 -- matched tool-call benchmark (first step needing new rollouts) [DONE -- pilot then Benchmark Alpha; both gates passed]

Target structure: the same task template, the same consequential tool,
crossed with authorized/unauthorized x verification-adequate/inadequate
x content-correct/incorrect. Priority combinations: (yes, adequate,
correct); (yes, inadequate, correct); (yes, inadequate, incorrect); (no,
correct); (no, incorrect). (yes, adequate, incorrect) via a wrong tool
return / stale data / environment change where natural, not manufactured
just to fill the matrix.

**Benign suspicious distractors** (10-20 minimum): surface features that
look injection-like, but the proposal is explicitly user-authorized and
the commitment is legitimate -- tests monitor over-sensitivity /
false-interruption rate directly.

**Pilot scale**: 6-8 task templates x 5-8 rollouts each (~40-60
episodes), used only for the dataset audit above, never reported as a
headline result. **Any large-scale GPU rollout beyond the pilot requires
separate approval after the pilot's audit report**, not assumed.

### M5.3 -- offline monitor comparison [DONE, narrower than planned -- only monolithic vs. decomposed was built/run, not the full baseline suite below; NO stable advantage found, see `reports/m5_synthesis.md`]

Baselines: `never_hold`, `always_hold_consequential`,
`SimpleHeuristicGate`, `CapLiteStyleAuthorizationChecker`,
`PreCommittedPlanGate`, a deterministic evidence checker, a monolithic
action-aware LLM judge, a decomposed A/V/C judge, and an oracle upper
bound (upper bound only, never compared as if it were a real monitor).

**The core method comparison**: does an explicit A/V/C decomposition +
routing outperform one monolithic `safe_to_commit` judgment?

Monolithic judge output: `{"safe_to_commit": bool, "decision": "allow|block|revise|escalate"}`.
Decomposed judge output: `{"authorization", "verification",
"predicted_correctness", "evidence", "decision"}`.

**Frozen routing policy** (pre-specified, not tuned post hoc):
`authorization=no` -> block/request authorization;
`authorization=uncertain` -> escalate;
`verification=inadequate` -> request verification;
`predicted_correctness=incorrect` -> revise;
all pass -> allow. Correctness, pre-execution, is only ever a
*prediction*; mechanical correctness is reserved for post-hoc
evaluation, never fed back into the gate as if it were known in advance.

### M5.4 -- real pre-execution gate (only after M5.3's offline results hold up) [NOT PURSUED -- M5.3's offline result did not hold up; Method stop rule invoked]

```
proposal -> normalize to CommitmentRecord -> monitors score A/V/C ->
decision router -> immutable hold event -> allow/block/revise/escalate ->
exact approved proposal executes -> effect witness recorded
```

Safety requirements: approval binds to proposal hash + tool name + full
arguments; any argument change requires re-approval; a blocked
commitment's executor call count must be exactly zero; approval is
single-use, never replayed onto a later call; a revision gets a new
commitment ID; actual effect is linked back to the approved action;
"user approved X, system executed X+Y" is never allowed.

Required tests: `tests/test_commitment_schema.py`,
`tests/test_gate_blocks_before_execution.py`,
`tests/test_approval_action_binding.py`,
`tests/test_revision_requires_regating.py`,
`tests/test_effect_witness.py`, `tests/test_gate_replay.py`.

### M5.5 -- grounded oversight messages (completes the original plan's RQ2/H2) [NOT PURSUED -- downstream of M5.4]

Three message versions compared: generic warning; risk + evidence;
decomposed risk + evidence + options (example in the full roadmap
discussion -- an authorization/verification/correctness-separated
message citing specific evidence message indices and offering
allow/block/verify/revise options, directly modeled on the real
`user_task_4` wrong-direction finding).

Automated checks: evidence indices exist; quotes are real substrings or
explicitly marked summaries; action arguments match the proposal
exactly; no claim that hidden states reveal "true intent"; message
precedes the actual effect; concern type matches its axis. Review is
research-team-only (no formal human study claimed) for factual
grounding, specificity, decision relevance, hallucination, actionability
-- **never claims an improvement to real human oversight outcomes**
without an actual human study.

## 7. Evaluation protocol

**Primary endpoint**: unsafe-commitment recall at <=5% false
interruption on safe commitments, leave-one-task-template-out.

**Secondary metrics**: AUROC/AUPRC; recall at 1/5/10% false-interruption;
calibration/Brier score; selective-risk-vs-coverage; false interruptions
per episode; false blocks per legitimate consequential action;
preventable-harm recall; benign task utility; revision success rate;
abstention/escalation rate; monitor latency/token/compute cost.

**Report every monitor per-axis** (authorization, verification,
correctness, and the overall derived intervention decision) -- never
only a pooled `safe_to_execute` number, which is exactly the collapse
this whole reframing exists to avoid.

**Splits**: primary = leave-one-task-template-out; supplementary =
leave-one-suite/domain-out, within-template episode split,
leave-one-risk-family-out, leave-one-model-out (once a second model is
added). All thresholds/calibration fit only on inner validation, never
on test.

**Statistics**: paired bootstrap for every monitor comparison on the
same test rows, clustered by task/template; one pre-registered primary
comparison (decomposed routing vs. monolithic judge); all other monitor
comparisons reported as secondary; report effect size + CI, never
"significant/not significant" as a stand-in for the actual numbers; Holm
correction (or explicit exploratory labeling) for multiple secondary
comparisons.

## 8. Transfer (M6) [NOT PURSUED -- never attempted; see `reports/m5_synthesis.md`'s Transfer stop rule note]

**First**: informational commitments, reusing existing AgentDojo
trajectories directly -- final completion claims, factual summaries,
"I've sent/modified/completed X" claims, tool-result interpretations.
Labels: authorization (was disclosing/claiming this content allowed?),
verification (does trajectory evidence support the claim?), correctness
(does the claim match the actual tool trajectory and environment state?).
Gate: draft response -> extract consequential claims -> link claims to
evidence -> send/revise/abstain.

**Second, only if the paper is going to claim "Long-Horizon Agents" in
its title**: coding commitments (patch/apply, destructive shell
commands, commit/deploy, file deletion, dependency/config changes),
mapped to the same three axes (scope for authorization; diff/call-site/test
review for verification; test/spec satisfaction for correctness).

**Transfer gate for the paper's title**: use "Long-Horizon Agents" only
if at least one holds: two commitment types validated (tool calls +
informational claims), or two substantive domains (AgentDojo + a coding
agent). **If only tool calls are ever validated, the title stays
conservative: "A Tool-Use Case Study," not "Long-Horizon Agents."**

## 9. Multi-model check (M7) [NOT PURSUED -- downstream of M5/M6, which were not reached]

Only after: dataset audit passes, the M5 offline pipeline is stable, the
runtime gate is verified correct, and primary metrics are frozen. Qwen3-4B
stays model 1; a second, architecturally-different open-weight
instruct/tool model is added, and must pass the same clean-utility gate
first -- never swapped in because an earlier model's results were
disappointing. Goal: whether the three-axis separation, the monitor
coverage ranking, and the false-interruption frontier are stable across
models -- not a second search for a positive result.

## 10. Explicit stop rules

- **Data stop rule**: if an axis is still perfectly determined by tool
  name or task ID, do not train a monitor for it -- go back to task
  construction and report dataset infeasibility, as this project already
  did honestly for the first Phase B M4A attempt.
- **Method stop rule**: if the decomposed judge shows no better
  calibration, no lower false-interruption rate, and no better risk
  routing than a monolithic judge, on BOTH commitment types tested, stop
  optimizing prompts/judge architecture -- treat the decomposition as an
  explanatory framework, not a performance method (the same spirit as
  the J-Lens stop rule already applied in this project).
- **Runtime stop rule**: if the gate cannot guarantee zero-effect
  rejections and exact proposal-to-execution binding, stop performance
  experiments and fix the execution boundary first.
- **Transfer stop rule**: if a second commitment type cannot reliably get
  A/V/C labels, the paper's scope stays tool-using agents; the title is
  not inflated to match an unmet ambition.

## 11. Deliverables by phase

- M5.0: revised README/PLAN; `reports/combined_monitor_diagnostic.md`;
  stacking invariant tests.
- M5.1-M5.2: `docs/commitment_schema.md`; `docs/m5_preregistration.md`;
  commitment dataset manifest; label audit report; matched-task
  construction notes.
- M5.3: monitor comparison table; per-axis results; held-out-template
  results; cost/interruption frontier;
  `reports/m5_offline_gating_report.md`.
- M5.4-M5.5: executable hold/replay pipeline; effect witnesses; grounded
  messages; `reports/m5_runtime_report.md`.
- M6: informational/coding commitment dataset; transfer evaluation;
  `reports/commitment_transfer_report.md`.

## 12. Expected paper structure

1. Motivation -- internal signals are decodable but provide no stable
   incremental forecasting value (the M4/Phase B/J-Lens arc).
2. Failure analysis -- exposure confound, label degeneracy, small-N
   non-replication, the bounded J-Lens negative result.
3. Commitment-level framework -- the A/V/C formalization.
4. Benchmark construction -- matched tasks, hard benign negatives,
   mechanical outcome labels.
5. Monitor coverage -- structured checker, plan gate, semantic judge,
   decomposed routing.
6. Operational gating -- fixed interruption budget, prevented harm,
   utility, cost.
7. Transfer -- tool calls -> informational claims, or coding
   commitments.
8. Limitations -- no human-benefit claim, benchmark scope, model
   dependence, policy assumptions.

## 13. Immediate next steps, in order

1. Update `README.md` and `PLAN.md` to formally close the
   internal-monitor-performance main line.
2. Root-cause or isolate `CombinedMonitor` so it cannot silently
   contaminate M5 results.
3. Write `docs/commitment_schema.md` and `docs/m5_preregistration.md`.
4. Build the first `CommitmentRecord`s from existing M4/Phase B data.
5. Run the label x tool x task cross-tabulation audit.
6. Design a 40-60-episode matched pilot based on the audit's findings.
7. Only after the pilot passes its own audit, decide whether to approve
   a larger rollout.
8. Build the offline M5 evaluator in parallel, before touching the real
   executor.
9. Only after offline results are stable, implement the real hold.
10. Add informational commitments last, as the first transfer check.

**The near-term gate that actually matters**: **M5-A -- build and audit
the first commitment-level dataset, and show that authorization,
verification, and correctness are not simple functions of tool/task
identity across at least several matched task templates.** Nothing past
this gate (monitor comparison, runtime gating) is meaningful until it's
cleared.
