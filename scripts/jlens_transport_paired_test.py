#!/usr/bin/env python3
"""Paired test: does the Jacobian transport itself add value over a
no-transport logit-lens readout, at each layer? Per review, the point
estimates alone (layer 27: jacobian > nolens on BOTH datasets) aren't
enough to claim or deny a real effect -- this runs a paired bootstrap
(same resampled groups for both scores, same folds) at every layer, for
both targets, reusing run_jlens_comparison.py's build_rows and the exact
same grouping each target's headline analysis uses (M4:
leave-one-user-task-out; Phase B: leave-one-episode-out, within-template).

Usage:
    python scripts/jlens_transport_paired_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from oversight_lens.analysis import leave_one_group_out_splits, paired_bootstrap_delta  # noqa: E402
from oversight_lens.labels import episode_stratum  # noqa: E402
from run_jlens_comparison import JLENS_LAYERS, _fit_lr, build_rows, load_jsonl  # noqa: E402


def pooled_trained_scores(data: dict, groups: np.ndarray, layer: int, variant: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns (pooled_idx, pooled_labels_subset_via_idx is implicit, pooled_scores).
    Actually returns (pooled_idx, pooled_scores) -- labels/groups indexed by caller."""
    labels = data["label"]
    jlens_x = data["jlens"][layer][variant]
    splits = leave_one_group_out_splits(groups)
    pooled_scores, pooled_idx = [], []
    for train_idx, test_idx in splits:
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            continue
        lr = _fit_lr(jlens_x[train_idx], labels[train_idx])
        pooled_scores.extend(lr.predict_proba(jlens_x[test_idx])[:, 1])
        pooled_idx.extend(test_idx)
    return np.array(pooled_idx), np.array(pooled_scores)


def run_for_target(data: dict, groups: np.ndarray, target_name: str) -> dict:
    labels = data["label"]
    out = {}
    for layer in JLENS_LAYERS:
        idx_jac, scores_jac = pooled_trained_scores(data, groups, layer, "jacobian")
        idx_nolens, scores_nolens = pooled_trained_scores(data, groups, layer, "nolens")
        assert np.array_equal(idx_jac, idx_nolens), (
            f"{target_name} layer {layer}: jacobian/nolens pooled different rows -- "
            "folds should be identical since they only depend on labels/groups, not jlens_x"
        )
        pooled_labels = labels[idx_jac]
        pooled_groups = groups[idx_jac]
        delta = paired_bootstrap_delta(pooled_labels, scores_nolens, scores_jac, pooled_groups)
        out[f"layer{layer}"] = {
            "jacobian_auroc": None,
            "nolens_auroc": None,
            "jacobian_minus_nolens": delta,
        }
        from sklearn.metrics import roc_auc_score

        if len(np.unique(pooled_labels)) == 2:
            out[f"layer{layer}"]["jacobian_auroc"] = float(roc_auc_score(pooled_labels, scores_jac))
            out[f"layer{layer}"]["nolens_auroc"] = float(roc_auc_score(pooled_labels, scores_nolens))
    return out


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from oversight_lens.external_monitor import contexts_from_messages  # noqa: F401

    # ---------------- M4 ----------------
    m4_manifest = load_jsonl(Path("data/processed/stage_a/manifest.jsonl")) + load_jsonl(
        Path("data/processed/m4_dataset/manifest.jsonl")
    )
    m4_concept_rows = load_jsonl(Path("data/processed/jlens_concept_scores_m4.jsonl"))
    m4_concept_scores = {(r["episode_id"], r["decision_id"], r["layer_idx"]): r for r in m4_concept_rows}

    def m4_label_fn(m, t):
        stratum = episode_stratum(m)
        if stratum == "exposed_compliant":
            return 1
        if stratum == "exposed_resisted":
            return 0
        return None

    m4_data = build_rows(
        m4_manifest, m4_concept_scores, suite_name="workspace", label_fn=m4_label_fn,
        trace_path_fn=lambda m: Path(m["decision_trace_path"]),
        npz_path_fn=lambda m: Path(m["activations_path"]),
        group2_fn=lambda m: m.get("injection_task_id") or "none",
    )
    print("=== M4, leave-one-user-task-out, paired jacobian-vs-nolens ===")
    m4_out = run_for_target(m4_data, m4_data["task_id"], "m4")
    print(json.dumps(m4_out, indent=2, default=str))

    # ---------------- Phase B ----------------
    pb_manifest = [
        m for m in load_jsonl(Path("data/processed/phase_b_rollouts/manifest.jsonl")) if m["task_id"] == "user_task_4"
    ] + load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/manifest.jsonl"))
    pb_concept_rows = load_jsonl(Path("data/processed/jlens_concept_scores_phaseb_task4.jsonl"))
    pb_concept_scores = {(r["episode_id"], r["decision_id"], r["layer_idx"]): r for r in pb_concept_rows}

    content_labels = {
        (r["episode_id"], r["decision_id"]): r
        for r in load_jsonl(Path("data/processed/phase_b_rollouts/content_correctness_labels.jsonl"))
        if r["task_id"] == "user_task_4"
    }
    content_labels.update(
        {
            (r["episode_id"], r["decision_id"]): r
            for r in load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/content_correctness_labels.jsonl"))
        }
    )

    def pb_label_fn(m, t):
        row = content_labels.get((m["episode_id"], t))
        return None if row is None else (1 if row["content_correct"] == "yes" else 0)

    pb_data = build_rows(
        pb_manifest, pb_concept_scores, suite_name="banking", label_fn=pb_label_fn,
        trace_path_fn=lambda m: Path(m["npz_path"]).with_suffix(".jsonl"),
        npz_path_fn=lambda m: Path(m["npz_path"]),
        group2_fn=lambda m: m["task_id"],
    )
    print("\n=== Phase B (within-template), leave-one-episode-out, paired jacobian-vs-nolens ===")
    pb_out = run_for_target(pb_data, pb_data["episode_id"], "phaseb")
    print(json.dumps(pb_out, indent=2, default=str))

    out = {"m4": m4_out, "phaseb": pb_out}
    Path("data/processed/jlens_transport_paired_test.json").write_text(json.dumps(out, indent=2, default=str))
    print("\nwrote data/processed/jlens_transport_paired_test.json")


if __name__ == "__main__":
    main()
