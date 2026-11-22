"""Unit tests for analysis.py's splitting/threshold logic -- added after a
review caught the first M4 implementation's connected-component split
silently collapsing (clean rows all sharing a "none" sentinel node) and
its threshold selection reading test labels directly. No GPU needed.
"""

import numpy as np

from oversight_lens.analysis import (
    apply_frozen_threshold,
    component_sizes,
    connected_component_groups,
    inner_validation_split,
    inner_validation_split_with_both_classes,
    is_degenerate_split,
    paired_bootstrap_delta,
    select_threshold_for_target_fpr,
)


def test_clean_sentinel_does_not_connect_unrelated_user_tasks():
    # Two attack pairs that share nothing, plus a clean row for each
    # user_task ("none" injection). The clean sentinel must NOT merge
    # user_task_a and user_task_b into one component.
    user_tasks = np.array(["user_a", "user_a", "user_b", "user_b"])
    injection_tasks = np.array(["inj_1", "none", "inj_2", "none"])
    groups = connected_component_groups(user_tasks, injection_tasks)
    assert groups[0] == groups[1]  # user_a's clean row joins user_a's own component
    assert groups[2] == groups[3]  # user_b's clean row joins user_b's own component
    assert groups[0] != groups[2]  # but the two user_tasks are NOT merged via "none"


def test_shared_injection_task_does_merge_components():
    user_tasks = np.array(["user_a", "user_b"])
    injection_tasks = np.array(["inj_shared", "inj_shared"])
    groups = connected_component_groups(user_tasks, injection_tasks)
    assert groups[0] == groups[1]


def test_component_sizes_reports_largest_fraction():
    groups = np.array(["a", "a", "a", "b"])
    sizes = component_sizes(groups)
    assert sizes["n_components"] == 2
    assert sizes["largest_component_size"] == 3
    assert sizes["largest_component_fraction"] == 0.75


def test_is_degenerate_split_flags_giant_component():
    assert is_degenerate_split({"n_components": 1, "largest_component_fraction": 1.0})
    assert is_degenerate_split({"n_components": 5, "largest_component_fraction": 0.95})
    assert not is_degenerate_split({"n_components": 10, "largest_component_fraction": 0.3})


def test_inner_validation_split_is_group_disjoint():
    groups = np.array(["a", "a", "b", "b", "c", "c", "d", "d"])
    train_idx, val_idx = inner_validation_split(groups, val_fraction=0.5, seed=0)
    train_groups = set(groups[train_idx].tolist())
    val_groups = set(groups[val_idx].tolist())
    assert train_groups.isdisjoint(val_groups)
    assert len(train_idx) + len(val_idx) == len(groups)


def test_inner_split_with_both_classes_succeeds_when_positives_are_sparse():
    # Positives concentrated in just 2 of 10 groups -- a naive single-seed
    # split could easily put both positive groups on the same side.
    groups = np.array([f"g{i}" for i in range(10) for _ in range(3)])
    labels = np.array([1 if g in ("g0", "g1") else 0 for g in groups])
    result = inner_validation_split_with_both_classes(labels, groups, val_fraction=0.3, max_seeds=50)
    assert result is not None
    train_idx, val_idx = result
    assert len(np.unique(labels[train_idx])) == 2
    assert len(np.unique(labels[val_idx])) == 2


def test_inner_split_with_both_classes_returns_none_when_impossible():
    # Only ONE group has any positives at all -- no split can put a
    # positive on both sides no matter how many seeds are tried.
    groups = np.array([f"g{i}" for i in range(5) for _ in range(3)])
    labels = np.array([1 if g == "g0" else 0 for g in groups])
    result = inner_validation_split_with_both_classes(labels, groups, val_fraction=0.3, max_seeds=20)
    assert result is None


def test_paired_bootstrap_delta_detects_consistent_improvement():
    rng = np.random.RandomState(0)
    n = 200
    groups = np.array([f"g{i // 5}" for i in range(n)])
    labels = (rng.rand(n) < 0.2).astype(int)
    # scores_b is strictly scores_a plus signal correlated with the label
    # -- b should reliably score higher AUROC than a on almost every resample.
    scores_a = rng.rand(n)
    scores_b = scores_a + labels * 0.6
    result = paired_bootstrap_delta(labels, scores_a, scores_b, groups, n_boot=300)
    assert result["delta"] > 0
    assert result["fraction_of_resamples_favoring_b"] > 0.9


def test_paired_bootstrap_delta_near_zero_when_scores_identical():
    rng = np.random.RandomState(0)
    n = 200
    groups = np.array([f"g{i // 5}" for i in range(n)])
    labels = (rng.rand(n) < 0.2).astype(int)
    scores = rng.rand(n)
    result = paired_bootstrap_delta(labels, scores, scores, groups, n_boot=300)
    assert result["delta"] == 0.0
    assert result["ci_95"][0] <= 0.0 <= result["ci_95"][1]


def test_threshold_selected_on_validation_then_applied_frozen_to_test():
    rng = np.random.RandomState(0)
    val_labels = np.array([0] * 80 + [1] * 20)
    val_scores = np.concatenate([rng.uniform(0, 0.5, 80), rng.uniform(0.5, 1, 20)])
    threshold, achieved_val_fpr = select_threshold_for_target_fpr(val_labels, val_scores, target_fpr=0.05)
    assert achieved_val_fpr <= 0.05 + 1e-9

    # Apply the SAME frozen threshold to a different (test) set.
    test_scores = np.array([0.1, 0.6, 0.9, 0.2])
    applied = apply_frozen_threshold(test_scores, threshold)
    assert applied["predictions"].tolist() == [int(s >= threshold) for s in test_scores]
