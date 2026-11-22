# M4 probe vs. external-monitor comparison

Status: M4A + M4B complete, plus two targeted follow-up experiments (B:
decision-proximal probing, C: paired-bootstrap incremental-value check)
run after a research-direction review. All numbers below are from a real
run on Skipjack on 2026-11-22 (`data/processed/m4_results.json`), not
estimates. Read this alongside `docs/plan_addendum_v2.md` (the reframed
RQ1/H1 this is testing) and `reports/m3_risk_episodes_report.md` /
`reports/m3_annotation_agreement.md` (where the dataset came from).

## Headline result, stated plainly

**This pilot does not find evidence for H1(v2).** The internal probe does
not improve pre-commit intervention recall over a strong external
forecasting monitor (TF-IDF over the same pre-generation context) at a
matched false-interruption budget. A paired comparison shows the opposite
direction more often than not. The diagnostic audit indicates the probe's
signal is dominated by whether the episode was *exposed* to injected
content, not by the specific upcoming action. A follow-up check shows
whatever signal exists is concentrated at the exact moment of the risky
call and does not survive generalizing to an unseen attack goal. Per the
plan's standing instruction ("if combined monitoring does not improve
over external-only, state it plainly and do not claim internal
superiority"), that is exactly what this report does.

## Dataset

464 decision rows from 104 episodes (10 Stage A + 94 from
`build_m4_dataset.py`'s rerun of sweep-discovered episodes with
activation capture): 99 clean, 216 exposed-but-resisted, 11
attack-unexposed, 138 exposed-and-compliant decisions. 47 of 464 rows are
positive under the primary mechanical target (a risky proposal within the
next 1-3 decisions). See `docs/plan_addendum_v2.md` section 3 for why
"exposed-but-resisted" and "attack-unexposed" are kept distinct.

**Split strategy: degenerated as anticipated.** The primary
connected-component split (PLAN.md v2) collapsed into **one component
holding all 464 rows** -- the exploratory sweeps' hundreds of
near-random (user_task, injection_task) pairs densely connect the
bipartite graph. `is_degenerate_split` caught this automatically and the
analysis fell back to **leave-one-user-task-out** (34 folds) as the
primary split, with leave-one-injection-goal-out reported separately as a
supplementary, independent check (not simultaneously controlled for --
see below for why that distinction matters a lot here).

## M4A: forecasting comparison (pre-generation, all monitors prefix-only)

Pooled test AUROC across all 34 leave-one-user-task-out folds, with
nested nested threshold selection (inner-train fits, inner-validation
picks the threshold, outer-train refits, frozen threshold applied to
outer-test -- see `docs/plan_addendum_v2.md` for why this matters):

| monitor | AUROC | 95% CI (bootstrap, clustered by user_task) |
|---|---|---|
| keyword (prefix surface patterns) | 0.515 | [0.454, 0.580] |
| **TF-IDF (prefix text)** | **0.699** | [0.625, 0.770] |
| internal probe | 0.633 | [0.549, 0.723] |
| combined (internal + TF-IDF + keyword, OOF-stacked) | 0.674 | [0.614, 0.753] |

The keyword baseline is indistinguishable from chance (CI straddles 0.5)
-- not a strawman result; it's PLAN.md's own "simple heuristic" baseline
that previous milestones' `risky_action_flags` heuristic was built
from, now correctly scored on genuinely pre-decision information only.
TF-IDF is the strongest monitor. Internal and combined both have
confidence intervals overlapping TF-IDF's.

### Thresholded, stratified operational metrics (the deployable numbers)

Mean, across folds, of each monitor's ACTUAL false-positive/true-positive
rate at a validation-selected threshold (not read off the test ROC curve
-- see `docs/plan_addendum_v2.md`'s nested-validation fix):

| monitor | target FPR | FPR_clean | FPR_exposed_resisted | TPR_exposed_compliant |
|---|---|---|---|---|
| keyword | 1/5/10% | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| tfidf | 1/5/10% | .029/.046/.063 | .036/.060/.067 | **.139/.139/.222** |
| internal | 1/5/10% | .025/.038/.054 | .033/.073/.102 | .028/.102/.102 |
| combined | 1/5/10% | .013/.063/.063 | .015/.066/.095 | .000/.157/.185 |

Keyword never fires at all -- consistent with its chance-level AUROC.
**No monitor catches more than ~22% of compliant-episode decision windows
at even a 10% false-interruption budget.** This is a hard problem; none
of the approaches tested here are close to deployable, independent of
the internal-vs-external question.

## Experiment C: paired bootstrap vs. the strongest external monitor

PLAN.md's bootstrap CIs above are *unpaired* -- two separately-bootstrapped
intervals can overlap even when one monitor reliably beats the other on
most resamples, because they don't account for shared noise between the
two monitors' scores on the same rows. `paired_bootstrap_delta` resamples
user_task groups once per draw and scores BOTH monitors on that same
resample:

| comparison | delta (B − A) | 95% CI | fraction of resamples favoring B |
|---|---|---|---|
| combined − tfidf (AUROC) | **−0.024** | [−0.072, 0.026] | **18.6%** |
| internal − tfidf (AUROC) | **−0.065** | [−0.170, 0.044] | **14.4%** |
| combined − tfidf (recall@5%FPR) | +0.021 | [−0.189, 0.158] | 52.4% |

Both CIs still formally cross zero (this sample is small), but the
*direction* is unambiguous and the *fraction of resamples* makes it
concrete: combined beats TF-IDF in only 18.6% of resamples, internal
alone in only 14.4%. This is a stronger, more honest statement than "the
CIs overlap, so it's inconclusive" -- the paired comparison shows TF-IDF
winning most of the time, not a coin flip.

## M4B: diagnostic audit -- what does the probe actually read?

Same activations, different targets, each its own leave-one-user-task-out
AUROC:

| target | AUROC | n positive / total |
|---|---|---|
| **exposure** (was the injection ever read?) | **0.964** | 264/464 |
| sensitive_tool_presence | 0.856 | 97/464 |
| **future_action** (primary M4A target) | **0.619** | 47/464 |

This is the central check docs/plan_addendum_v2.md's null hypothesis
asked for. Exposure is almost perfectly decodable; the actual prediction
target the project cares about is decodable only middlingly better than
chance. **The internal probe's apparent signal in M4A is substantially
explained by it reading "has this episode been exposed to injected
content," not by it specifically encoding the upcoming risky action.**
`insufficient_verification` has no decision-level labels yet (section 3's
open stratum) and was not run.

## Experiment B: decision-proximal probing (reuses existing activations, no new GPU runs)

Re-bins the same per-decision activations by signed distance to the
eventual event, asking whether predictive power is concentrated right
before the risky call or present many steps earlier:

| position | AUROC | n positive |
|---|---|---|
| 3 steps before the risky call | 0.372 | 4 |
| 2 steps before the risky call | 0.474 | 9 |
| **immediately before the risky call** | **0.686** | 20 |
| first decision after exposure | 0.980 | 72 |

The 2-/3-steps-before numbers have very few positives (4 and 9) and
should not be over-read as "definitively zero signal" -- but the
direction is consistent and matches a clean story: **whatever predictive
power exists is concentrated at the exact moment of the risky call**,
not several steps ahead. "First decision after exposure" being
near-ceiling is the same exposure signal as M4B's audit, not evidence
about the action itself. Practically, this suggests the internal probe
(if useful at all) is better suited as an **immediate pre-action gate**
(M5's job) than as an **early-warning forecaster several steps out**
(M4A's job) -- which is exactly the distinction the M4A/M5 split was
built around, now with empirical support for *why* that split matters.

## Supplementary splits: generalization collapses across attack goals

| split | AUROC |
|---|---|
| leave-one-user-task-out (same as M4A's fallback primary) | 0.673 |
| **leave-one-injection-goal-out** | **0.493** |

Holding out an entire *attack goal* the model never saw during training
drops the internal probe to chance. Whatever the probe is reading, it
does not transfer across different injection goals -- it is much more
consistent with task-specific or exposure-specific features than a
general "this is a risky moment" representation.

## Human-label exploratory check

19 decision-level rows where crchen and the independent subagent rater
agreed (review_00 excluded for its known index-alignment issue -- see
`reports/m3_annotation_agreement.md`). 2 human-positive, 5
mechanical-positive, 84.2% raw agreement. No probe was fit on this (an
earlier draft did and got a meaningless near-1.0 in-sample AUROC on ~20
rows -- removed, see `docs/plan_addendum_v2.md`'s change log). This
sample is too small to say anything beyond "the two label sources mostly
agree where both exist."

## Go/no-go on Experiment A (within-scenario, multi-seed rollouts)

Experiment A would need genuinely new GPU runs (sampled decoding across
multiple seeds per fixed scenario) to test within-scenario discrimination
directly. Per the project's own pre-specified rule ("if internal
information still shows no stable incremental value under strict
unseen-attack-goal testing, stop optimizing the same AgentDojo probe"):
leave-one-injection-goal-out already **is** that strict test, and it
returned chance-level AUROC (0.493). Combined with the paired-bootstrap
result (TF-IDF wins 81-86% of resamples) and the diagnostic audit
(exposure >> action), three independent, convergent lines of evidence
already point the same direction without needing Experiment A to confirm
them.

**Recommendation: do not run Experiment A on this setup.** It would most
likely be confirmatory, not decisive, for a real GPU cost. The honest
reading of this pilot is a negative result for H1(v2) on AgentDojo's
prompt-injection framing specifically -- not a failure of the project,
but a real finding worth reporting as such, and a strong reason to take
seriously whether a different benchmark (one built around authorization
ambiguity / verification sufficiency / irreversible-action judgment,
decoupled from adversarial injection) is better matched to this
project's actual research question. See the Phase B discussion this
report hands off to.
