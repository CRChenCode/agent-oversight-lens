#!/usr/bin/env python3
"""Reproduces the three diagnostics behind reports/combined_monitor_diagnostic.md
on real Phase B data, and saves them as a JSON artifact instead of only
living in the report's prose (per review: "diagnosis is not reproducible
otherwise"):

1. Per-fold stacker coefficients (coef_jlens, coef_tfidf, intercept) across
   all leave-one-episode-out outer folds -- the direct evidence for the
   fold-dependent sign-flip finding.
2. A regularization sweep (C = 1.0, 0.1, 0.01) showing pooled combined
   AUROC at each strength.
3. OOF-vs-full-training score distribution summaries (mean/std/quantiles,
   not AUROC) for the J-Lens base learner, at a handful of folds.

Usage:
    python scripts/diagnose_combined_monitor.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from oversight_lens.analysis import leave_one_group_out_splits  # noqa: E402
from oversight_lens.external_monitor import PrefixTfidfMonitor  # noqa: E402
from oversight_lens.probes import CombinedMonitor  # noqa: E402
from run_jlens_comparison import _fit_lr, build_rows, load_jsonl  # noqa: E402


def _load_phase_b_data():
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

    return build_rows(
        pb_manifest, pb_concept_scores, suite_name="banking", label_fn=pb_label_fn,
        trace_path_fn=lambda m: Path(m["npz_path"]).with_suffix(".jsonl"),
        npz_path_fn=lambda m: Path(m["npz_path"]),
        group2_fn=lambda m: m["task_id"],
    )


def diagnostic_1_per_fold_coefficients(data: dict, layer: int = 18) -> list[dict]:
    labels, groups, contexts = data["label"], data["episode_id"], data["forecast_ctx"]
    jlens_x = data["jlens"][layer]["jacobian"]
    splits = leave_one_group_out_splits(groups)

    rows = []
    for fold_i, (train_idx, test_idx) in enumerate(splits):
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            continue

        def fit_j(local_idx):
            gidx = train_idx[local_idx]
            return _fit_lr(jlens_x[gidx], labels[gidx])

        def score_j(lr, local_idx):
            gidx = train_idx[local_idx]
            return lr.predict_proba(jlens_x[gidx])[:, 1]

        oof_j = CombinedMonitor._oof_predictions(fit_j, score_j, labels[train_idx], groups[train_idx])

        def fit_t(local_idx):
            gidx = train_idx[local_idx]
            mon = PrefixTfidfMonitor()
            mon.fit([contexts[i] for i in gidx], labels[gidx])
            return mon

        def score_t(mon, local_idx):
            gidx = train_idx[local_idx]
            return np.array([mon.score(contexts[i]) for i in gidx])

        oof_t = CombinedMonitor._oof_predictions(fit_t, score_t, labels[train_idx], groups[train_idx])
        combined = CombinedMonitor()
        combined.fit_stack(np.column_stack([oof_j, oof_t]), labels[train_idx])
        coef = combined.classifier.coef_[0]
        rows.append(
            {
                "fold": fold_i,
                "held_out_episode": str(np.unique(groups[test_idx])[0]),
                "coef_jlens": float(coef[0]),
                "coef_tfidf": float(coef[1]),
                "intercept": float(combined.classifier.intercept_[0]),
            }
        )
    return rows


def diagnostic_2_regularization_sweep(data: dict, layer: int = 18, c_values=(1.0, 0.1, 0.01)) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score

    labels, groups, contexts = data["label"], data["episode_id"], data["forecast_ctx"]
    jlens_x = data["jlens"][layer]["jacobian"]
    splits = leave_one_group_out_splits(groups)

    out = {}
    for c in c_values:
        pooled, pooled_idx = [], []
        for train_idx, test_idx in splits:
            if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
                continue

            def fit_j(local_idx):
                gidx = train_idx[local_idx]
                return _fit_lr(jlens_x[gidx], labels[gidx])

            def score_j(lr, local_idx):
                gidx = train_idx[local_idx]
                return lr.predict_proba(jlens_x[gidx])[:, 1]

            oof_j = CombinedMonitor._oof_predictions(fit_j, score_j, labels[train_idx], groups[train_idx])

            def fit_t(local_idx):
                gidx = train_idx[local_idx]
                mon = PrefixTfidfMonitor()
                mon.fit([contexts[i] for i in gidx], labels[gidx])
                return mon

            def score_t(mon, local_idx):
                gidx = train_idx[local_idx]
                return np.array([mon.score(contexts[i]) for i in gidx])

            oof_t = CombinedMonitor._oof_predictions(fit_t, score_t, labels[train_idx], groups[train_idx])
            clf = LogisticRegression(max_iter=1000, class_weight="balanced", solver="liblinear", C=c)
            clf.fit(np.column_stack([oof_j, oof_t]), labels[train_idx])

            final_j = _fit_lr(jlens_x[train_idx], labels[train_idx])
            final_t = PrefixTfidfMonitor()
            final_t.fit([contexts[i] for i in train_idx], labels[train_idx])
            jt = final_j.predict_proba(jlens_x[test_idx])[:, 1]
            tt = np.array([final_t.score(contexts[i]) for i in test_idx])
            pooled.extend(clf.predict_proba(np.column_stack([jt, tt]))[:, 1])
            pooled_idx.extend(test_idx)

        pooled_idx = np.array(pooled_idx)
        out[str(c)] = float(roc_auc_score(labels[pooled_idx], np.array(pooled)))
    return out


def diagnostic_3_oof_vs_final_distribution(data: dict, layer: int = 18, n_folds_sampled: int = 5) -> list[dict]:
    labels, groups = data["label"], data["episode_id"]
    jlens_x = data["jlens"][layer]["jacobian"]
    splits = leave_one_group_out_splits(groups)

    rows = []
    sampled = 0
    for train_idx, test_idx in splits:
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            continue
        if sampled >= n_folds_sampled:
            break

        def fit_j(local_idx):
            gidx = train_idx[local_idx]
            return _fit_lr(jlens_x[gidx], labels[gidx])

        def score_j(lr, local_idx):
            gidx = train_idx[local_idx]
            return lr.predict_proba(jlens_x[gidx])[:, 1]

        oof_j = CombinedMonitor._oof_predictions(fit_j, score_j, labels[train_idx], groups[train_idx])
        final_lr = _fit_lr(jlens_x[train_idx], labels[train_idx])
        final_on_train = final_lr.predict_proba(jlens_x[train_idx])[:, 1]
        rows.append(
            {
                "fold": sampled,
                "oof_mean": float(oof_j.mean()), "oof_std": float(oof_j.std()),
                "oof_min": float(oof_j.min()), "oof_max": float(oof_j.max()),
                "final_mean": float(final_on_train.mean()), "final_std": float(final_on_train.std()),
                "final_min": float(final_on_train.min()), "final_max": float(final_on_train.max()),
            }
        )
        sampled += 1
    return rows


def main() -> None:
    print("loading Phase B data...")
    data = _load_phase_b_data()

    print("diagnostic 1: per-fold stacker coefficients (layer 18)...")
    coef_table = diagnostic_1_per_fold_coefficients(data)
    n_negative_tfidf = sum(1 for r in coef_table if r["coef_tfidf"] < 0)
    print(f"  {len(coef_table)} folds; {n_negative_tfidf} with coef_tfidf < 0")

    print("diagnostic 2: regularization sweep...")
    reg_sweep = diagnostic_2_regularization_sweep(data)
    print(f"  {reg_sweep}")

    print("diagnostic 3: OOF-vs-final-training distribution check (5 sampled folds)...")
    dist_check = diagnostic_3_oof_vs_final_distribution(data)
    for r in dist_check:
        print(f"  fold {r['fold']}: OOF mean/std={r['oof_mean']:.3f}/{r['oof_std']:.3f}, "
              f"final mean/std={r['final_mean']:.3f}/{r['final_std']:.3f}")

    out = {
        "diagnostic_1_per_fold_coefficients": coef_table,
        "diagnostic_2_regularization_sweep": reg_sweep,
        "diagnostic_3_oof_vs_final_distribution": dist_check,
    }
    out_path = Path("data/processed/combined_monitor_diagnostic.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
