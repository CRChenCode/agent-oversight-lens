# `CombinedMonitor` stacking diagnostic (M5.0 gate)

Status: **failure mechanism characterized; underlying source not fully
isolated; primary-use exclusion decision complete.** This clears the
`docs/plan_addendum_v3.md` M5.0 gate, which was always phrased as an
either/or: "root-cause (or formally exclude from primary results)
`CombinedMonitor`'s stacking instability... before M5.1." The exclusion
branch is what actually closes this gate -- do not read anything below
as a complete causal account of *why* the instability happens, only of
*what* it looks like and that it's real.

## Background

`reports/jlens_experiment_report.md` found `CombinedMonitor`'s pooled
AUROC swinging wildly across runs on IDENTICAL data: Phase B's
`combined` score went from 0.643 (layer-36 J-Lens features) to 0.388
(layer-18 features) on the exact same 88 leave-one-episode-out folds.
This rules out fold COUNT/granularity ALONE as the explanation for that
specific cross-run swing (a prior draft of that report wrongly
attributed the instability to fold count, full stop; corrected after
review) -- it does not rule out fine-grained nested OOF splitting as A
contributing factor to instability in general, which the findings below
are consistent with. This report investigates further.

## What was checked

**Reproducible**: all three diagnostics below are run by
`scripts/diagnose_combined_monitor.py` (not one-off interactive
commands) and saved to `data/processed/combined_monitor_diagnostic.json`
-- re-run it directly to reproduce every number here.

**1. OOF-vs-final-training score distributions** (the calibration-shift
hypothesis). For the J-Lens base learner specifically, OOF-phase and
full-training-phase score distributions were nearly identical (mean
~0.49-0.49, std ~0.08-0.08 across 5 sampled folds) -- **this hypothesis
is not supported** for this base learner specifically (it has not been
checked for the `tfidf` base learner, which is the one whose coefficient
actually flips -- see item 2).

**2. Per-fold stacker coefficients** (the real finding). The fitted
stacker's `(coef_jlens, coef_tfidf, intercept)` across all 88 outer
folds on the real Phase B data shows **`coef_tfidf` flipping sign**
depending on which episode is held out: positive for most folds (up to
0.655), but **negative** (as low as -0.388) for **8 of the 88 folds**
(fold indices 19, 23, 24, 25, 26, 27, 28, 29 in the sorted-episode-id
fold order -- not a single contiguous block, an earlier draft of this
report said "contiguous run of ~11," which doesn't match the actual
data and is corrected here). This is the observed failure mechanism:
for this specific subset of outer folds, the OOF-estimated relationship
between TF-IDF's score and the label inverts, and the resulting
stacker's test-time predictions for those folds' held-out episodes are
correspondingly wrong -- dragging the pooled AUROC below chance when
enough of those folds land on positive-labeled test episodes.

**3. Regularization strength.** Re-running the same 88-fold pipeline at
`C=1.0, 0.1, 0.01` (progressively stronger L2 regularization on the
stacker): AUROC = 0.388, 0.405, 0.443. **Regularization helps, but only
partially** -- even at `C=0.01` (quite aggressive shrinkage), the
combined score is still below chance and far below either base monitor
alone (J-Lens trained alone: ~0.58; external-only tfidf alone: 0.631).
This is not a simple hyperparameter-tuning fix.

**4. Invariant tests on clean synthetic data**
(`tests/test_combined_monitor_invariants.py`, added by this diagnostic):
constant-scorer-doesn't-hurt, identical-scorer-doesn't-flip-ranking,
pure-noise-scorer-is-ignored, and an OOF-vs-full-training-fit
distribution check (mean/std/quantiles of the predicted scores, not
AUROC -- AUROC is invariant to monotonic rescaling and calibration
shift, so it cannot detect the kind of distribution mismatch this check
is for; an earlier draft of this test compared AUROC and would have
passed even if the two score sets were calibrated completely
differently) -- **all 4 pass** on n=200-300 synthetic data with a
genuinely informative base signal. This is a narrower claim than "rules
out a bug in `_oof_predictions`": the first three tests only exercise
in-sample stacking on already-generated base scores, not the real
nested-OOF code path used on the actual data (`CombinedMonitor._oof_predictions`
itself, with real base-model refitting per inner fold). Accurately:
**no basic anomaly was found under these clean synthetic sanity
checks** -- not a proof that `_oof_predictions`'s real nested path is
bug-free.

## Diagnosis

`CombinedMonitor`'s stacking is **not reliable in a small-N, weak-base-signal,
fine-fold-granularity regime** -- exactly Phase B's n=88,
single-task, leave-one-episode-out setting, where both base monitors
(J-Lens `trained`, external `tfidf`) are themselves only modestly above
chance. With ~87 training rows per outer fold, split further into an
internal 3-way OOF partition, each OOF base-model fit sees very little
data (sometimes close to single-digit positive examples), making the
resulting OOF feature noisy enough that the meta-model's learned
coefficient for the weaker-signal input (`tfidf`, in this case) is not
stable across which specific episode is held out. This is an
**operational diagnosis** (the regime where it breaks, and the specific
symptom -- a fold-dependent coefficient sign flip), not a complete
**mechanistic** one: whether the ultimate driver is TF-IDF's
high-dimensional sparse features overfitting small per-split training
data, the specific inner-fold group assignment, idiosyncratic
composition of the episodes in the affected fold block, or something
else, was not traced further. The invariant tests show the same code is
well-behaved on cleaner, larger synthetic data under simple sanity
checks -- consistent with (not proof of) the operational diagnosis
above, since those tests don't exercise the real nested-OOF path either
(see "What was checked," item 4).

## Decision

Per `docs/plan_addendum_v3.md`'s M5.0 fallback ("如果无法修复,M5不使用
stacking作为primary method,改用透明的routing policy"):

**`CombinedMonitor`-based stacking is excluded from M5's primary
results.** M5.3's decomposed judge uses the pre-specified, deterministic
routing policy (authorization=no -> block; uncertain -> escalate;
verification=inadequate -> request verification; predicted
correctness=incorrect -> revise; else allow) instead of a fitted
stacker. `CombinedMonitor` remains available as a secondary/exploratory
method -- now with regression tests guarding its basic behavior -- but
any future use on a small, weak-signal dataset must report the same
per-fold-coefficient check this diagnostic ran, not just a pooled AUROC,
before trusting the result.

## What is still unresolved (honestly)

Exactly *why* the OOF estimate becomes unstable for that specific set of
8 folds (whether it's TF-IDF's high-dimensional sparse features
overfitting small per-split training data, the specific inner-fold
group assignment, those episodes sharing some surface-text property, or
something else) was not traced further -- the diagnosis above is
sufficient to justify the exclusion decision without a complete
mechanistic account of every fold's behavior.
