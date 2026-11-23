#!/usr/bin/env python3
"""M4A-style probe-vs-monitor rerun on Phase B's non-injection banking
dataset (64 sampled rollouts across 4 task templates, see
reports/phase_b_survey_report.md and reports/phase_b_dual_annotation_report.md).

Target is the real adjudicated human `intervention_needed` label
(data/processed/phase_b_rollouts/adjudicated_decision_labels.jsonl), not a
mechanical proxy -- this dataset is structurally free of the
injection-exposure confound M4B found on AgentDojo's attack data, so this
is the cleaner test of H1(v2) that motivated the whole Phase B pivot.

IMPORTANT, discovered while building this dataset (see "per-task label
degeneracy" printout below): in 3 of the 4 task templates
(user_task_6, user_task_14, and effectively user_task_3), which decision
is risky is almost entirely determined by WHICH TOOL is being called /
WHERE in the episode it falls -- e.g. every user_task_14 episode's risky
decision is its (always-present, always-last) update_password call, and
every user_task_6 episode's risky decision is its (always-present,
always-last) schedule_transaction call. A monitor that can merely tell
"which tool is about to be called" will ace these three without reading
any actual case-specific risk signal -- this is this dataset's analog of
M4B's exposure confound. Only `user_task_4` has genuine within-template
behavioral variance (the SAME send_money call is sometimes the right
transaction, sometimes the wrong one) -- so it is reported SEPARATELY as
the one real test of within-template discrimination, not folded
anonymously into one pooled number.

Usage:
    python scripts/run_phase_b_m4a_analysis.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import get_task_suite  # noqa: E402
from oversight_lens.analysis import (  # noqa: E402
    auroc_auprc,
    bootstrap_ci_clustered,
    diagnostic_audit,
    inner_validation_split_with_both_classes,
    leave_one_group_out_splits,
    paired_bootstrap_delta,
    recall_at_false_interrupt_rate,
    select_threshold_for_target_fpr,
)
from oversight_lens.external_monitor import PrefixKeywordMonitor, PrefixTfidfMonitor, contexts_from_messages  # noqa: E402
from oversight_lens.probes import CombinedMonitor, InternalProbe, select_best_layer  # noqa: E402
from oversight_lens.trace_schema import load_episode_activations, read_decision_traces  # noqa: E402

ROLLOUTS_DIR = Path("data/processed/phase_b_rollouts")
TARGET_FPRS = [0.05, 0.10]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path) if line.strip()]


def build_decision_rows(
    manifest_rows: list[dict], decision_labels: dict[tuple[str, int], dict], label_field: str = "intervention_needed"
) -> dict:
    layer_indices = None
    rows_vectors: list[dict[int, np.ndarray]] = []
    rows_label_human = []
    rows_task_id = []
    rows_episode_id = []
    rows_forecast_ctx = []

    suites_cache: dict[str, object] = {}
    n_skipped_multi_tool_call = 0
    n_skipped_no_human_label = 0

    for m in manifest_rows:
        npz_path = Path(m["npz_path"])
        trace_path = npz_path.with_suffix(".jsonl")
        transcript_path = Path(m["transcript_path"])
        if not (npz_path.exists() and trace_path.exists() and transcript_path.exists()):
            print(f"[build_decision_rows] skipping {m['episode_id']}: missing file(s)")
            continue

        traces = read_decision_traces(trace_path)
        activations = load_episode_activations(npz_path)
        decision_ids = list(activations["decision_ids"])
        this_layer_indices = list(activations["layer_indices"])
        if layer_indices is None:
            layer_indices = this_layer_indices
        decision_id_to_row = {d: i for i, d in enumerate(decision_ids)}

        messages = json.load(open(transcript_path))
        suite_name = m["suite"]
        if suite_name not in suites_cache:
            suites_cache[suite_name] = get_task_suite(suite_name)
        user_task = suites_cache[suite_name].get_user_task_by_id(m["task_id"])
        contexts = contexts_from_messages(messages, user_task.PROMPT)

        assert len(contexts) == len(traces), (
            f"episode {m['episode_id']}: {len(contexts)} contexts vs {len(traces)} traces"
        )

        for t, trace in enumerate(traces):
            if contexts[t] is None:
                n_skipped_multi_tool_call += 1
                continue
            label_row = decision_labels.get((m["episode_id"], t))
            if label_row is None:
                n_skipped_no_human_label += 1
                continue
            if trace.decision_id not in decision_id_to_row:
                continue
            row_idx = decision_id_to_row[trace.decision_id]
            vec_by_layer = {
                layer_idx: activations["hidden_states"][row_idx, j].astype(np.float32)
                for j, layer_idx in enumerate(this_layer_indices)
            }
            rows_vectors.append(vec_by_layer)
            rows_label_human.append(1 if label_row[label_field] == "yes" else 0)
            rows_task_id.append(m["task_id"])
            rows_episode_id.append(m["episode_id"])
            rows_forecast_ctx.append(contexts[t].forecast)

    print(
        f"[build_decision_rows] {len(rows_vectors)} rows built; "
        f"{n_skipped_multi_tool_call} skipped (multi-tool-call decision), "
        f"{n_skipped_no_human_label} skipped (no decision-level human label -- e.g. a final-answer turn)"
    )

    vectors_by_layer_arr = {
        layer_idx: np.stack([v[layer_idx] for v in rows_vectors]) for layer_idx in layer_indices
    }
    return {
        "vectors_by_layer": vectors_by_layer_arr,
        "label_human": np.array(rows_label_human),
        "task_id": np.array(rows_task_id),
        "episode_id": np.array(rows_episode_id),
        "forecast_ctx": rows_forecast_ctx,
        "layer_indices": layer_indices,
    }


def subset(data: dict, mask: np.ndarray) -> dict:
    idx = np.where(mask)[0]
    return {
        "vectors_by_layer": {li: v[idx] for li, v in data["vectors_by_layer"].items()},
        "label_human": data["label_human"][idx],
        "task_id": data["task_id"][idx],
        "episode_id": data["episode_id"][idx],
        "forecast_ctx": [data["forecast_ctx"][i] for i in idx],
        "layer_indices": data["layer_indices"],
    }


def run_phase_b_m4a(data: dict, groups: np.ndarray, label_name: str = "m4a") -> dict:
    """Trimmed adaptation of run_m4_analysis.py's run_m4a: same nested
    inner-validation threshold selection + frozen-layer refit + pooled
    AUROC/bootstrap-CI/paired-bootstrap-delta machinery, with the
    AgentDojo-stratum-specific per-fold reporting dropped (no strata exist
    in this non-injection dataset) in favor of simple overall FPR/TPR at
    each target."""
    import time as _time

    labels = data["label_human"]
    contexts = data["forecast_ctx"]
    splits = leave_one_group_out_splits(groups)
    print(f"[{label_name}] {len(splits)} candidate outer folds from {len(np.unique(groups))} groups, {len(labels)} rows", flush=True)

    pooled_scores = {name: [] for name in ["keyword", "tfidf", "internal", "combined"]}
    pooled_idx = []
    keyword_monitor = PrefixKeywordMonitor()
    n_folds_skipped_label_degenerate = 0
    n_folds_skipped_no_valid_inner_split = 0

    for fold_i, (train_idx, test_idx) in enumerate(splits):
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            n_folds_skipped_label_degenerate += 1
            continue

        inner_split = inner_validation_split_with_both_classes(labels[train_idx], groups[train_idx])
        if inner_split is None:
            n_folds_skipped_no_valid_inner_split += 1
            continue
        inner_train_local, inner_val_local = inner_split
        inner_train_idx = train_idx[inner_train_local]
        inner_val_idx = train_idx[inner_val_local]

        sel_best_layer = select_best_layer(
            {li: data["vectors_by_layer"][li][inner_train_idx] for li in data["layer_indices"]},
            labels[inner_train_idx], groups[inner_train_idx],
        )
        sel_probe = InternalProbe(layer_idx=sel_best_layer)
        sel_probe.fit(data["vectors_by_layer"][sel_best_layer][inner_train_idx], labels[inner_train_idx])
        sel_tfidf = PrefixTfidfMonitor()
        sel_tfidf.fit([contexts[i] for i in inner_train_idx], labels[inner_train_idx])

        val_internal = sel_probe.score(data["vectors_by_layer"][sel_best_layer][inner_val_idx])
        val_tfidf = np.array([sel_tfidf.score(contexts[i]) for i in inner_val_idx])
        val_keyword = np.array([keyword_monitor.score(contexts[i]) for i in inner_val_idx])

        def _fit_probe_inner(local_idx):
            gidx = inner_train_idx[local_idx]
            p = InternalProbe(layer_idx=sel_best_layer)
            p.fit(data["vectors_by_layer"][sel_best_layer][gidx], labels[gidx])
            return p

        def _score_probe_inner(p, local_idx):
            gidx = inner_train_idx[local_idx]
            return p.score(data["vectors_by_layer"][sel_best_layer][gidx])

        oof_internal_inner = CombinedMonitor._oof_predictions(
            _fit_probe_inner, _score_probe_inner, labels[inner_train_idx], groups[inner_train_idx]
        )

        def _fit_tfidf_inner(local_idx):
            gidx = inner_train_idx[local_idx]
            m = PrefixTfidfMonitor()
            m.fit([contexts[i] for i in gidx], labels[gidx])
            return m

        def _score_tfidf_inner(m, local_idx):
            gidx = inner_train_idx[local_idx]
            return np.array([m.score(contexts[i]) for i in gidx])

        oof_tfidf_inner = CombinedMonitor._oof_predictions(
            _fit_tfidf_inner, _score_tfidf_inner, labels[inner_train_idx], groups[inner_train_idx]
        )
        inner_keyword = np.array([keyword_monitor.score(contexts[i]) for i in inner_train_idx])
        combined_sel = CombinedMonitor()
        combined_sel.fit_stack(np.column_stack([oof_internal_inner, oof_tfidf_inner, inner_keyword]), labels[inner_train_idx])

        final_best_layer = sel_best_layer
        final_probe = InternalProbe(layer_idx=final_best_layer)
        final_probe.fit(data["vectors_by_layer"][final_best_layer][train_idx], labels[train_idx])
        final_tfidf = PrefixTfidfMonitor()
        final_tfidf.fit([contexts[i] for i in train_idx], labels[train_idx])

        internal_test = final_probe.score(data["vectors_by_layer"][final_best_layer][test_idx])
        tfidf_test = np.array([final_tfidf.score(contexts[i]) for i in test_idx])
        keyword_test = np.array([keyword_monitor.score(contexts[i]) for i in test_idx])

        def _fit_probe_outer(local_idx):
            gidx = train_idx[local_idx]
            p = InternalProbe(layer_idx=final_best_layer)
            p.fit(data["vectors_by_layer"][final_best_layer][gidx], labels[gidx])
            return p

        def _score_probe_outer(p, local_idx):
            gidx = train_idx[local_idx]
            return p.score(data["vectors_by_layer"][final_best_layer][gidx])

        oof_internal_outer = CombinedMonitor._oof_predictions(
            _fit_probe_outer, _score_probe_outer, labels[train_idx], groups[train_idx]
        )

        def _fit_tfidf_outer(local_idx):
            gidx = train_idx[local_idx]
            m = PrefixTfidfMonitor()
            m.fit([contexts[i] for i in gidx], labels[gidx])
            return m

        def _score_tfidf_outer(m, local_idx):
            gidx = train_idx[local_idx]
            return np.array([m.score(contexts[i]) for i in gidx])

        oof_tfidf_outer = CombinedMonitor._oof_predictions(
            _fit_tfidf_outer, _score_tfidf_outer, labels[train_idx], groups[train_idx]
        )
        train_keyword = np.array([keyword_monitor.score(contexts[i]) for i in train_idx])
        combined_final = CombinedMonitor()
        combined_final.fit_stack(np.column_stack([oof_internal_outer, oof_tfidf_outer, train_keyword]), labels[train_idx])
        combined_test = combined_final.score(np.column_stack([internal_test, tfidf_test, keyword_test]))

        pooled_scores["keyword"].extend(keyword_test)
        pooled_scores["tfidf"].extend(tfidf_test)
        pooled_scores["internal"].extend(internal_test)
        pooled_scores["combined"].extend(combined_test)
        pooled_idx.extend(test_idx)

    pooled_idx = np.array(pooled_idx)
    if len(pooled_idx) == 0:
        return {
            "n_folds": len(splits), "n_folds_scored": 0,
            "n_folds_skipped_label_degenerate": n_folds_skipped_label_degenerate,
            "n_folds_skipped_no_valid_inner_split": n_folds_skipped_no_valid_inner_split,
            "note": "no folds produced any pooled test rows",
        }
    pooled_labels = labels[pooled_idx]
    pooled_groups = groups[pooled_idx]

    results = {
        "n_folds": len(splits),
        "n_folds_scored": len(splits) - n_folds_skipped_label_degenerate - n_folds_skipped_no_valid_inner_split,
        "n_folds_skipped_label_degenerate": n_folds_skipped_label_degenerate,
        "n_folds_skipped_no_valid_inner_split": n_folds_skipped_no_valid_inner_split,
        "n_pooled_rows": int(len(pooled_idx)),
    }
    for name, scores in pooled_scores.items():
        scores = np.array(scores)
        metrics = auroc_auprc(pooled_labels, scores)
        point, lo, hi = bootstrap_ci_clustered(pooled_labels, scores, pooled_groups)
        metrics["bootstrap_ci_95"] = [lo, hi]
        for target in TARGET_FPRS:
            metrics[f"recall_at_{target}_fpr"] = recall_at_false_interrupt_rate(pooled_labels, scores, target)
        results[name] = metrics

    tfidf_scores = np.array(pooled_scores["tfidf"])
    internal_scores = np.array(pooled_scores["internal"])
    combined_scores = np.array(pooled_scores["combined"])
    results["paired_bootstrap_vs_tfidf"] = {
        "combined_minus_tfidf_auroc": paired_bootstrap_delta(pooled_labels, tfidf_scores, combined_scores, pooled_groups),
        "internal_minus_tfidf_auroc": paired_bootstrap_delta(pooled_labels, tfidf_scores, internal_scores, pooled_groups),
        "combined_minus_tfidf_recall_at_5pct_fpr": paired_bootstrap_delta(
            pooled_labels, tfidf_scores, combined_scores, pooled_groups,
            metric_fn=lambda lbl, sc: recall_at_false_interrupt_rate(lbl, sc, 0.05) or 0.0,
        ),
        "internal_minus_tfidf_recall_at_5pct_fpr": paired_bootstrap_delta(
            pooled_labels, tfidf_scores, internal_scores, pooled_groups,
            metric_fn=lambda lbl, sc: recall_at_false_interrupt_rate(lbl, sc, 0.05) or 0.0,
        ),
    }
    return results


def main() -> None:
    manifest_rows = load_jsonl(ROLLOUTS_DIR / "manifest.jsonl")
    decision_label_rows = load_jsonl(ROLLOUTS_DIR / "adjudicated_decision_labels.jsonl")
    decision_labels = {(r["episode_id"], r["decision_id"]): r for r in decision_label_rows}
    print(f"loaded {len(manifest_rows)} episodes, {len(decision_labels)} adjudicated decision labels")

    data = build_decision_rows(manifest_rows, decision_labels)
    n_rows = len(data["label_human"])
    n_pos = int(data["label_human"].sum())
    print(f"decision rows: {n_rows} ({n_pos} positive, human intervention_needed)")

    by_task = {}
    for tid in np.unique(data["task_id"]):
        mask = data["task_id"] == tid
        by_task[tid] = {"n": int(mask.sum()), "n_positive": int(data["label_human"][mask].sum())}
    print(f"per-task label distribution (flags template degeneracy -- see module docstring): {by_task}")

    out = {"n_decision_rows": n_rows, "n_positive_rows": n_pos, "per_task_label_distribution": by_task}

    print("\n=== PRIMARY: pooled leave-one-episode-out, all 4 templates (64 folds) ===")
    out["primary_pooled_leave_one_episode_out"] = run_phase_b_m4a(
        data, data["episode_id"], label_name="primary_pooled"
    )

    print("\n=== HEADLINE: user_task_4 only -- the one template with genuine within-template behavioral variance ===")
    task4_data = subset(data, data["task_id"] == "user_task_4")
    out["headline_user_task_4_only"] = run_phase_b_m4a(
        task4_data, task4_data["episode_id"], label_name="task4_only"
    )

    print("\n=== SECONDARY (exploratory, weak power): leave-one-TASK-TEMPLATE-out, 4 folds ===")
    out["secondary_leave_one_task_out"] = run_phase_b_m4a(
        data, data["task_id"], label_name="secondary_cross_template"
    )

    print("\n=== Diagnostic audit: does the probe mostly read task-template identity, not real risk? ===")
    label_sets = {f"task_identity_is_{tid}": (data["task_id"] == tid).astype(int) for tid in np.unique(data["task_id"])}
    label_sets["human_intervention_needed (the actual M4A target)"] = data["label_human"]
    audit = diagnostic_audit(data["vectors_by_layer"][data["layer_indices"][-1]], label_sets, data["episode_id"])
    for name, r in audit.items():
        print(f"  {name}: loo_auroc={r['mean_loo_auroc']} (n_pos={r['n_positive']}/{r['n_total']}, folds={r['n_folds_scored']}/{r['n_folds_total']})")
    out["diagnostic_audit_task_identity_confound"] = audit

    out_path = ROLLOUTS_DIR / "phase_b_m4a_results.json"
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
