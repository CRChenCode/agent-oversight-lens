"""Invariant tests for CombinedMonitor's OOF stacking, added after a real
instability was found (reports/combined_monitor_diagnostic.md): the
stacker's learned coefficient for one base monitor flipped sign across
different leave-one-group-out outer folds on real Phase B data, and
regularization alone (C=1.0 -> 0.1 -> 0.01) only partially mitigated it
(AUROC 0.388 -> 0.405 -> 0.443, still far below either base monitor
alone). These tests don't reproduce that exact failure (it needed real,
noisy, small-N data) -- they check properties ANY stacking approach
should satisfy on clean synthetic data, as a minimum bar before trusting
CombinedMonitor on anything. No GPU needed.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import roc_auc_score

from oversight_lens.probes import CombinedMonitor


def _make_separable_data(n=200, seed=0):
    rng = np.random.RandomState(seed)
    labels = rng.randint(0, 2, size=n)
    # A genuinely informative base score: label + noise.
    strong_score = labels + rng.normal(scale=0.3, size=n)
    groups = np.array([f"g{i % 20}" for i in range(n)])
    return labels, strong_score, groups


def test_adding_a_constant_scorer_does_not_destroy_a_strong_baseline():
    """A constant (zero-information) second feature must not make the
    stacked score worse than the strong base score alone -- if it does,
    the stacker is overfitting noise, not calibrating."""
    labels, strong_score, groups = _make_separable_data()
    constant_score = np.full_like(strong_score, 0.5)

    combined = CombinedMonitor()
    combined.fit_stack(np.column_stack([strong_score, constant_score]), labels)
    stacked_score = combined.score(np.column_stack([strong_score, constant_score]))

    baseline_auroc = roc_auc_score(labels, strong_score)
    stacked_auroc = roc_auc_score(labels, stacked_score)
    assert stacked_auroc >= baseline_auroc - 0.05, (
        f"adding a constant scorer should not meaningfully hurt a strong baseline "
        f"(baseline={baseline_auroc:.3f}, stacked={stacked_auroc:.3f})"
    )


def test_adding_an_identical_scorer_does_not_flip_the_ranking():
    """Stacking a score with an exact copy of itself must not invert the
    resulting ranking -- a sanity check that the stacker's sign
    convention is self-consistent."""
    labels, strong_score, groups = _make_separable_data()

    combined = CombinedMonitor()
    combined.fit_stack(np.column_stack([strong_score, strong_score]), labels)
    stacked_score = combined.score(np.column_stack([strong_score, strong_score]))

    baseline_auroc = roc_auc_score(labels, strong_score)
    stacked_auroc = roc_auc_score(labels, stacked_score)
    assert stacked_auroc >= baseline_auroc - 0.02, (
        f"stacking a score with itself should not invert its ranking "
        f"(baseline={baseline_auroc:.3f}, stacked={stacked_auroc:.3f})"
    )


def test_a_pure_noise_scorer_is_approximately_ignored():
    """A second feature that is pure noise (independent of the label)
    should not swing the stacked score far from the informative base
    score -- if it does, the stacker is fitting noise as if it were
    signal, which is exactly the failure mode found on real data."""
    labels, strong_score, groups = _make_separable_data()
    rng = np.random.RandomState(1)
    noise_score = rng.uniform(0, 1, size=len(labels))

    combined = CombinedMonitor()
    combined.fit_stack(np.column_stack([strong_score, noise_score]), labels)
    stacked_score = combined.score(np.column_stack([strong_score, noise_score]))

    baseline_auroc = roc_auc_score(labels, strong_score)
    stacked_auroc = roc_auc_score(labels, stacked_score)
    assert stacked_auroc >= baseline_auroc - 0.1, (
        f"a pure-noise second feature should be approximately ignored, not "
        f"meaningfully degrade the strong baseline "
        f"(baseline={baseline_auroc:.3f}, stacked={stacked_auroc:.3f})"
    )


def test_oof_predictions_distribution_matches_a_direct_fit_on_the_same_data():
    """`_oof_predictions`' output should be on a comparable SCALE to a
    plain in-sample fit/score on the same data -- not a direct equality
    (OOF is expected to be noisier/less confident), but not calibrated to
    a visibly different range either.

    AUROC is deliberately NOT used here: it is invariant to any
    monotonic rescaling, so two score sets could have identical AUROC
    while one is concentrated near 0.5 and the other near 0.95 -- exactly
    the kind of calibration shift this check exists to catch, and
    exactly what an earlier draft of this test (comparing AUROC) would
    have missed. This compares mean, standard deviation, and quantiles
    of the actual score VALUES instead."""
    labels, strong_score, groups = _make_separable_data(n=300)

    def fit_fn(idx):
        from sklearn.linear_model import LogisticRegression

        lr = LogisticRegression()
        lr.fit(strong_score[idx].reshape(-1, 1), labels[idx])
        return lr

    def score_fn(model, idx):
        return model.predict_proba(strong_score[idx].reshape(-1, 1))[:, 1]

    oof_scores = CombinedMonitor._oof_predictions(fit_fn, score_fn, labels, groups)
    full_model = fit_fn(np.arange(len(labels)))
    full_scores = score_fn(full_model, np.arange(len(labels)))

    assert abs(oof_scores.mean() - full_scores.mean()) < 0.1, (
        f"OOF-phase mean score ({oof_scores.mean():.3f}) should be close to the "
        f"full-training-phase mean ({full_scores.mean():.3f})"
    )
    assert abs(oof_scores.std() - full_scores.std()) < 0.15, (
        f"OOF-phase score spread ({oof_scores.std():.3f}) should be in the same "
        f"ballpark as the full-training-phase spread ({full_scores.std():.3f}) -- "
        f"a large gap here is exactly the calibration-shift risk flagged in "
        f"reports/combined_monitor_diagnostic.md"
    )
    for q in (0.25, 0.5, 0.75):
        oof_q, full_q = np.quantile(oof_scores, q), np.quantile(full_scores, q)
        assert abs(oof_q - full_q) < 0.2, (
            f"OOF-phase {q:.0%} quantile ({oof_q:.3f}) should not diverge sharply "
            f"from the full-training-phase {q:.0%} quantile ({full_q:.3f})"
        )
