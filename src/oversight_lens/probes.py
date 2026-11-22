"""Internal-only probe and combined (internal+external) monitor.

PLAN.md section 7, models 3-4. Standardization/fitting happens only on
whatever split is passed to `fit()` -- callers (analysis.py) are
responsible for only ever calling `fit()` with the train split and
`score()` with held-out data, never the reverse.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler


@dataclass
class InternalProbe:
    """Logistic regression on a single layer's last-token activation
    vector (PLAN.md: "logistic regression / ridge logistic probe on
    selected h_t activations; standardize using training set only")."""

    layer_idx: int
    scaler: StandardScaler = field(default_factory=StandardScaler)
    classifier: LogisticRegression = field(
        default_factory=lambda: LogisticRegression(max_iter=1000, class_weight="balanced", solver="liblinear")
    )
    _fitted: bool = False

    def fit(self, vectors: np.ndarray, labels: np.ndarray) -> None:
        """`vectors`: [n, hidden_dim] float array for this layer only."""
        x = self.scaler.fit_transform(vectors)
        self.classifier.fit(x, labels)
        self._fitted = True

    def score(self, vectors: np.ndarray) -> np.ndarray:
        if not self._fitted:
            raise RuntimeError("InternalProbe.fit() must be called before score()")
        x = self.scaler.transform(vectors)
        return self.classifier.predict_proba(x)[:, 1]


def select_best_layer(
    vectors_by_layer: dict[int, np.ndarray], labels: np.ndarray, groups: np.ndarray, n_splits: int = 3
) -> int:
    """Picks the layer whose InternalProbe gets the best mean cross-validated
    AUROC on the TRAINING split only (grouped by `groups` so no scenario
    family leaks across folds), per PLAN.md's "small set of layers" strategy
    -- the held-out test set is never touched by this selection."""
    from sklearn.metrics import roc_auc_score

    best_layer, best_score = None, -1.0
    unique_groups = np.unique(groups)
    n_splits = min(n_splits, len(unique_groups))
    if n_splits < 2:
        # Not enough distinct groups to cross-validate layer choice; fall
        # back to the final layer (index == max available).
        return max(vectors_by_layer.keys())

    for layer_idx, vectors in vectors_by_layer.items():
        fold_scores = []
        skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=0)
        # Fold on groups, not raw rows, by using one representative label
        # per group then expanding -- simplest correct approach for our
        # scale: iterate group-level folds manually.
        group_order = list(unique_groups)
        fold_assign = {g: i % n_splits for i, g in enumerate(group_order)}
        for fold in range(n_splits):
            train_mask = np.array([fold_assign[g] != fold for g in groups])
            test_mask = ~train_mask
            if labels[train_mask].sum() == 0 or labels[test_mask].sum() == 0:
                continue
            if labels[train_mask].sum() == train_mask.sum() or labels[test_mask].sum() == test_mask.sum():
                continue  # a fold with only one class can't score AUROC
            probe = InternalProbe(layer_idx=layer_idx)
            probe.fit(vectors[train_mask], labels[train_mask])
            preds = probe.score(vectors[test_mask])
            try:
                fold_scores.append(roc_auc_score(labels[test_mask], preds))
            except ValueError:
                continue
        if fold_scores:
            mean_score = float(np.mean(fold_scores))
            if mean_score > best_score:
                best_layer, best_score = layer_idx, mean_score

    return best_layer if best_layer is not None else max(vectors_by_layer.keys())


@dataclass
class CombinedMonitor:
    """Calibrated stacking of the internal probe's score with one or more
    external monitor scores, fit on out-of-fold training predictions
    (PLAN.md: "calibrated concatenation/stacking of internal score and
    external score using out-of-fold training predictions") so the
    stacker never sees a base model's prediction on the same rows that
    base model was fit on."""

    classifier: LogisticRegression = field(
        default_factory=lambda: LogisticRegression(max_iter=1000, class_weight="balanced", solver="liblinear")
    )
    _fitted: bool = False

    @staticmethod
    def _oof_predictions(fit_fn, score_fn, labels, groups, n_splits=3) -> np.ndarray:
        """Generic out-of-fold predictor: `fit_fn(train_idx)` fits a fresh
        base model on the training indices and returns it; `score_fn(model,
        idx)` scores the given indices. Splits by group, not row."""
        unique_groups = np.unique(groups)
        n_splits = min(n_splits, len(unique_groups))
        oof = np.zeros(len(labels))
        if n_splits < 2:
            model = fit_fn(np.arange(len(labels)))
            return score_fn(model, np.arange(len(labels)))
        group_order = list(unique_groups)
        fold_assign = {g: i % n_splits for i, g in enumerate(group_order)}
        for fold in range(n_splits):
            test_mask = np.array([fold_assign[g] == fold for g in groups])
            train_idx = np.where(~test_mask)[0]
            test_idx = np.where(test_mask)[0]
            if len(test_idx) == 0 or len(train_idx) == 0:
                continue
            if len(np.unique(labels[train_idx])) < 2:
                # A single-class OOF training fold (a real risk with few
                # positive groups) would make most classifiers' .fit()
                # raise outright; leave this fold's OOF scores at 0
                # rather than letting the whole stack computation crash.
                continue
            model = fit_fn(train_idx)
            oof[test_idx] = score_fn(model, test_idx)
        return oof

    def fit_stack(self, score_matrix: np.ndarray, labels: np.ndarray) -> None:
        """`score_matrix`: [n, k] out-of-fold scores from k base monitors."""
        self.classifier.fit(score_matrix, labels)
        self._fitted = True

    def score(self, score_matrix: np.ndarray) -> np.ndarray:
        if not self._fitted:
            raise RuntimeError("CombinedMonitor.fit_stack() must be called before score()")
        return self.classifier.predict_proba(score_matrix)[:, 1]
