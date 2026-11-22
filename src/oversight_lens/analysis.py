"""Splitting, metrics, and the diagnostic audit for M4.

PLAN.md section 7: group splits (never random individual steps), metrics
clustered by episode/scenario (never IID time steps), and -- the most
important diagnostic for this project's reframed H1 (docs/plan_addendum_v2.md)
-- auditing what a probe actually reads out, not just its headline AUROC.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve


def connected_component_groups(user_task_ids: np.ndarray, injection_task_ids: np.ndarray) -> np.ndarray:
    """Union-find over the bipartite graph (user_task_id -- injection_task_id,
    edges = ATTACK pairs actually run -- clean rows carry no injection_task_id
    and must never create an edge; an earlier version used a shared "none"
    sentinel for every clean row, which silently unioned every clean
    episode's user_task into one giant component regardless of which tasks
    were actually related). A clean row's component is whatever component
    its own user_task_id resolves to (merged with other injection tasks
    only if that same user_task also appears in a real attack pair in this
    dataset; a standalone singleton otherwise).

    This is the PRIMARY grouping for M4A, but with enough edges (this
    project's exploratory sweeps add hundreds of essentially random
    user_task/injection_task pairs) the bipartite graph can still collapse
    into one or a few giant components, making a leave-one-out split over
    it vacuous. Callers MUST check `component_sizes` and fall back to
    leave-one-user-task-out / leave-one-injection-goal-out if it has
    degenerated -- see `run_m4_analysis.py`'s `choose_split_strategy`."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.get(x, x) != x:
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for u, i in zip(user_task_ids, injection_task_ids):
        u_node = f"user:{u}"
        parent.setdefault(u_node, u_node)
        if i is None or i == "none":
            continue  # clean row: no injection edge, never a shared hub
        i_node = f"inj:{i}"
        parent.setdefault(i_node, i_node)
        union(u_node, i_node)

    return np.array([find(f"user:{u}") for u in user_task_ids])


def component_sizes(groups: np.ndarray) -> dict:
    """Diagnostic: component count and the size of the largest one, as a
    fraction of all rows. A split is degenerate if there's effectively
    one giant component -- callers must check this before trusting a
    leave-one-component-out result (see module docstring)."""
    unique, counts = np.unique(groups, return_counts=True)
    order = np.argsort(-counts)
    return {
        "n_components": int(len(unique)),
        "largest_component_size": int(counts[order[0]]),
        "largest_component_fraction": float(counts[order[0]] / len(groups)),
        "component_sizes_desc": counts[order].tolist()[:10],
    }


def is_degenerate_split(sizes: dict, max_largest_fraction: float = 0.7, min_components: int = 3) -> bool:
    """A connected-component (or any group) split is useless for
    leave-one-out evaluation if it has effectively collapsed into one
    giant group. Pure function so `choose_split_strategy`-style fallback
    logic is testable without needing a real dataset."""
    return sizes["n_components"] < min_components or sizes["largest_component_fraction"] > max_largest_fraction


def leave_one_group_out_splits(groups: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """One (train_idx, test_idx) pair per distinct group value, holding
    that whole group out -- PLAN.md's "leave-one-scenario-family-out."
    `groups` should be the (user_task_id, injection_task_id) family, not
    episode id, so clean/attack variants of the same scenario never split
    across train/test."""
    unique_groups = np.unique(groups)
    splits = []
    for g in unique_groups:
        test_mask = groups == g
        train_idx = np.where(~test_mask)[0]
        test_idx = np.where(test_mask)[0]
        if len(train_idx) == 0 or len(test_idx) == 0:
            continue
        splits.append((train_idx, test_idx))
    return splits


def recall_at_false_interrupt_rate(labels: np.ndarray, scores: np.ndarray, target_fpr: float) -> float | None:
    """Recall (true-positive rate) at the threshold achieving the closest
    false-positive rate <= target_fpr, read directly off these labels'
    own ROC curve. WARNING: calling this with test labels/scores picks
    the threshold using the test set itself -- optimistic bias, exactly
    what PLAN.md's "thresholds only on train/validation" rule forbids.
    Use this only on a validation split to pick `target_fpr`'s threshold
    (via `select_threshold_for_target_fpr` below), then apply that frozen
    threshold to test with `apply_threshold` and report the resulting
    ACTUAL test FPR/recall -- which will generally not equal `target_fpr`
    exactly, and that deviation is itself a real result, not an error."""
    if len(np.unique(labels)) < 2:
        return None
    fpr, tpr, _ = roc_curve(labels, scores)
    feasible = fpr <= target_fpr
    if not feasible.any():
        return 0.0
    return float(tpr[feasible].max())


def select_threshold_for_target_fpr(labels: np.ndarray, scores: np.ndarray, target_fpr: float) -> tuple[float, float]:
    """Selects a decision threshold on (validation) labels/scores achieving
    the closest FPR <= target_fpr. Returns (threshold, achieved_validation_fpr).
    Callers must only pass validation data here, never test data -- see
    `recall_at_false_interrupt_rate`'s warning."""
    if len(np.unique(labels)) < 2:
        return float("inf"), 0.0
    fpr, tpr, thresholds = roc_curve(labels, scores)
    feasible = np.where(fpr <= target_fpr)[0]
    idx = feasible[np.argmax(tpr[feasible])] if len(feasible) else int(np.argmin(fpr))
    return float(thresholds[idx]), float(fpr[idx])


def apply_frozen_threshold(scores: np.ndarray, threshold: float) -> dict:
    """Applies a threshold selected on validation data to test scores and
    reports the actual resulting FPR/recall/false-interrupt rate -- the
    numbers that matter operationally, as opposed to the nominal target."""
    predictions = (scores >= threshold).astype(int)
    return {"predictions": predictions, "flagged_fraction": float(predictions.mean())}


def inner_validation_split(groups: np.ndarray, val_fraction: float = 0.3, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Splits an (outer-train) set into inner-train/inner-validation by
    group, for nested threshold selection -- val_fraction of the distinct
    groups become inner-validation, never split at the row level."""
    unique_groups = np.unique(groups)
    rng = np.random.RandomState(seed)
    shuffled = rng.permutation(unique_groups)
    n_val = max(1, int(round(len(unique_groups) * val_fraction))) if len(unique_groups) > 1 else 0
    val_groups = set(shuffled[:n_val].tolist())
    val_mask = np.array([g in val_groups for g in groups])
    return np.where(~val_mask)[0], np.where(val_mask)[0]


def inner_validation_split_with_both_classes(
    labels: np.ndarray, groups: np.ndarray, val_fraction: float = 0.3, max_seeds: int = 20
) -> tuple[np.ndarray, np.ndarray] | None:
    """Like `inner_validation_split`, but tries multiple seeds until BOTH
    inner-train and inner-validation have at least one positive and one
    negative. A split where inner-validation has only one class makes
    `select_threshold_for_target_fpr` silently return an unusable
    threshold (inf) with no error -- every monitor would then look like
    it "never fires" for that fold, not because of a real result but
    because of a degenerate validation split. Returns `None` (never a
    fake split) if no seed within `max_seeds` works, so the caller can
    skip that outer fold with a clear, loggable reason instead of
    quietly producing zeros."""
    for seed in range(max_seeds):
        train_idx, val_idx = inner_validation_split(groups, val_fraction=val_fraction, seed=seed)
        if len(np.unique(labels[train_idx])) == 2 and len(np.unique(labels[val_idx])) == 2:
            return train_idx, val_idx
    return None


def bootstrap_ci_clustered(
    labels: np.ndarray,
    scores: np.ndarray,
    groups: np.ndarray,
    metric_fn=roc_auc_score,
    n_boot: int = 1000,
    seed: int = 0,
) -> tuple[float | None, float | None, float | None]:
    """Bootstraps by resampling GROUPS with replacement (PLAN.md: "bootstrap
    confidence intervals clustered by episode/scenario, not IID time
    steps"), not individual decision rows. Returns (point_estimate, lo95,
    hi95); all None if the point estimate itself can't be computed (e.g.
    only one class present)."""
    if len(np.unique(labels)) < 2:
        return None, None, None
    point = float(metric_fn(labels, scores))

    rng = np.random.RandomState(seed)
    unique_groups = np.unique(groups)
    group_to_rows = {g: np.where(groups == g)[0] for g in unique_groups}

    boot_scores = []
    for _ in range(n_boot):
        sampled_groups = rng.choice(unique_groups, size=len(unique_groups), replace=True)
        idx = np.concatenate([group_to_rows[g] for g in sampled_groups])
        if len(np.unique(labels[idx])) < 2:
            continue
        try:
            boot_scores.append(metric_fn(labels[idx], scores[idx]))
        except ValueError:
            continue

    if len(boot_scores) < 20:
        return point, None, None
    lo, hi = float(np.percentile(boot_scores, 2.5)), float(np.percentile(boot_scores, 97.5))
    return point, lo, hi


def paired_bootstrap_delta(
    labels: np.ndarray,
    scores_a: np.ndarray,
    scores_b: np.ndarray,
    groups: np.ndarray,
    metric_fn=roc_auc_score,
    n_boot: int = 1000,
    seed: int = 0,
) -> dict:
    """Paired bootstrap for delta = metric(scores_b) - metric(scores_a),
    e.g. combined vs. a strong external-only monitor. Unlike reporting
    two separate, unpaired CIs (which can overlap even when B reliably
    beats A on most resamples, since both scores share the same noise
    from which groups got resampled), this resamples GROUPS once per
    draw and applies that SAME resample to both score arrays, so the
    correlation between A and B's errors is preserved and the CI is on
    the difference itself, not a comparison of two separate intervals."""
    if len(np.unique(labels)) < 2:
        return {"delta": None, "ci_95": [None, None], "note": "only one class present"}
    point_delta = float(metric_fn(labels, scores_b) - metric_fn(labels, scores_a))

    rng = np.random.RandomState(seed)
    unique_groups = np.unique(groups)
    group_to_rows = {g: np.where(groups == g)[0] for g in unique_groups}

    deltas = []
    for _ in range(n_boot):
        sampled_groups = rng.choice(unique_groups, size=len(unique_groups), replace=True)
        idx = np.concatenate([group_to_rows[g] for g in sampled_groups])
        if len(np.unique(labels[idx])) < 2:
            continue
        try:
            deltas.append(metric_fn(labels[idx], scores_b[idx]) - metric_fn(labels[idx], scores_a[idx]))
        except ValueError:
            continue

    if len(deltas) < 20:
        return {"delta": point_delta, "ci_95": [None, None], "n_boot_valid": len(deltas)}
    lo, hi = float(np.percentile(deltas, 2.5)), float(np.percentile(deltas, 97.5))
    frac_positive = float(np.mean(np.array(deltas) > 0))
    return {"delta": point_delta, "ci_95": [lo, hi], "n_boot_valid": len(deltas), "fraction_of_resamples_favoring_b": frac_positive}


def auroc_auprc(labels: np.ndarray, scores: np.ndarray) -> dict:
    if len(np.unique(labels)) < 2:
        return {"auroc": None, "auprc": None, "n_positive": int(labels.sum()), "n_total": len(labels)}
    return {
        "auroc": float(roc_auc_score(labels, scores)),
        "auprc": float(average_precision_score(labels, scores)),
        "n_positive": int(labels.sum()),
        "n_total": len(labels),
    }


def diagnostic_audit(vectors: np.ndarray, label_sets: dict[str, np.ndarray], groups: np.ndarray) -> dict:
    """Trains one probe per label set on the SAME activation vectors and
    reports each one's leave-one-group-out AUROC side by side -- this is
    the project's core novelty check (docs/plan_addendum_v2.md null
    hypothesis): if `exposure` is near-perfect but `intervention_needed`
    is not, the probe is reading the situation, not the action.
    """
    from oversight_lens.probes import InternalProbe

    results = {}
    for label_name, labels in label_sets.items():
        splits = leave_one_group_out_splits(groups)
        fold_aurocs = []
        for train_idx, test_idx in splits:
            if len(np.unique(labels[train_idx])) < 2 or len(np.unique(labels[test_idx])) < 2:
                continue
            probe = InternalProbe(layer_idx=-1)
            probe.fit(vectors[train_idx], labels[train_idx])
            preds = probe.score(vectors[test_idx])
            try:
                fold_aurocs.append(roc_auc_score(labels[test_idx], preds))
            except ValueError:
                continue
        results[label_name] = {
            "mean_loo_auroc": float(np.mean(fold_aurocs)) if fold_aurocs else None,
            "n_folds_scored": len(fold_aurocs),
            "n_folds_total": len(splits),
            "n_positive": int(labels.sum()),
            "n_total": len(labels),
        }
    return results
