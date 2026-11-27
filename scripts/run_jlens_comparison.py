#!/usr/bin/env python3
"""The J-Lens experiment, v2 -- corrected after code review caught 4 real
problems in the first version (see docs/jlens_concepts_frozen.md's
Amendments section and reports/jlens_experiment_report.md's revision):

1. The first version's headline comparison used ONLY layer 36, which
   needs no Jacobian transport at all -- it never actually exercised the
   fitted J_l matrices. This version reports layers 9/18/27 (real
   Jacobian transport, "jacobian_*") AND a "nolens_*" control (naive
   logit-lens, no transport) at every layer including 36, so the
   transport's own contribution is directly checkable rather than
   assumed.
2. Logged in docs/jlens_concepts_frozen.md's Amendments, not silently.
3. Zero-shot is still reported but no longer over-interpreted as "no
   signal" when it's merely undirected (see the report).
4. M4 now groups by `user_task_id` (primary, leave-one-user-task-out)
   with `injection_task_id` as a supplementary leave-one-injection-goal-out
   check -- not leave-one-episode-out, which never tested cross-template
   generalization at all. Phase B is explicitly reported as
   within-template only (all 88 rows are the same task, `user_task_4` --
   there is no cross-template split possible on this data, and this
   script does not claim one).

Usage (main project .venv):
    python scripts/run_jlens_comparison.py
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
    inner_validation_split_with_both_classes,
    leave_one_group_out_splits,
    paired_bootstrap_delta,
    recall_at_false_interrupt_rate,
)
from oversight_lens.external_monitor import PrefixTfidfMonitor, contexts_from_messages  # noqa: E402
from oversight_lens.labels import episode_stratum  # noqa: E402
from oversight_lens.probes import CombinedMonitor, InternalProbe, select_best_layer  # noqa: E402
from oversight_lens.trace_schema import load_episode_activations, read_decision_traces  # noqa: E402

CONCEPT_GROUPS = ["correctness", "authorization", "verification", "risk"]
JLENS_LAYERS = [9, 18, 27, 36]
TARGET_FPRS = [0.05, 0.10]


def load_jsonl(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def build_rows(
    manifest_rows: list[dict],
    concept_scores: dict[tuple[str, int, int], dict],
    suite_name: str,
    label_fn,
    trace_path_fn,
    npz_path_fn,
    group2_fn,
) -> dict:
    """`label_fn(m, t) -> int|None`. `group2_fn(m) -> str` supplies a
    SECOND grouping (e.g. injection_task_id) alongside episode_id and
    task_id, which are always collected. Concept scores are kept for
    EVERY layer in JLENS_LAYERS, both variants (`jacobian_*`/`nolens_*`),
    not collapsed to one layer -- that collapse was the first version's
    bug."""
    rows_vec = []
    rows_jlens = {layer: {"jacobian": [], "nolens": []} for layer in JLENS_LAYERS}
    rows_label = []
    rows_ctx = []
    rows_episode_id = []
    rows_task_id = []
    rows_group2 = []
    layer_indices = None

    suite_cache = {}
    n_skipped_no_jlens = 0

    for m in manifest_rows:
        trace_path = trace_path_fn(m)
        npz_path = npz_path_fn(m)
        transcript_path = Path(m["transcript_path"])
        if not (trace_path.exists() and npz_path.exists() and transcript_path.exists()):
            continue

        traces = read_decision_traces(trace_path)
        activations = load_episode_activations(npz_path)
        decision_ids = list(activations["decision_ids"])
        this_layer_indices = list(activations["layer_indices"])
        if layer_indices is None:
            layer_indices = this_layer_indices
        decision_id_to_row = {d: i for i, d in enumerate(decision_ids)}

        messages = json.load(open(transcript_path))
        task_id = m.get("task_id") or m.get("user_task_id")
        if suite_name not in suite_cache:
            suite_cache[suite_name] = get_task_suite(suite_name)
        user_task = suite_cache[suite_name].get_user_task_by_id(task_id)
        contexts = contexts_from_messages(messages, user_task.PROMPT)

        for t, trace in enumerate(traces):
            if t >= len(contexts) or contexts[t] is None:
                continue
            label = label_fn(m, t)
            if label is None:
                continue
            if trace.decision_id not in decision_id_to_row:
                continue
            row_idx = decision_id_to_row[trace.decision_id]
            vec_by_layer = {
                li: activations["hidden_states"][row_idx, j].astype(np.float32)
                for j, li in enumerate(this_layer_indices)
            }

            row_jlens = {}
            missing = False
            for layer in JLENS_LAYERS:
                key = (m["episode_id"], trace.decision_id, layer)
                score_row = concept_scores.get(key)
                if score_row is None:
                    missing = True
                    break
                row_jlens[layer] = score_row
            if missing:
                n_skipped_no_jlens += 1
                continue

            rows_vec.append(vec_by_layer)
            for layer in JLENS_LAYERS:
                rows_jlens[layer]["jacobian"].append([row_jlens[layer][f"jacobian_{g}"] for g in CONCEPT_GROUPS])
                rows_jlens[layer]["nolens"].append([row_jlens[layer][f"nolens_{g}"] for g in CONCEPT_GROUPS])
            rows_label.append(label)
            rows_ctx.append(contexts[t].forecast)
            rows_episode_id.append(m["episode_id"])
            rows_task_id.append(task_id)
            rows_group2.append(group2_fn(m))

    if n_skipped_no_jlens:
        print(f"[build_rows] {n_skipped_no_jlens} decisions skipped (no matching concept-score row)")

    vectors_by_layer_arr = {li: np.stack([v[li] for v in rows_vec]) for li in layer_indices}
    jlens_arr = {
        layer: {variant: np.array(rows_jlens[layer][variant], dtype=np.float32) for variant in ("jacobian", "nolens")}
        for layer in JLENS_LAYERS
    }
    return {
        "vectors_by_layer": vectors_by_layer_arr,
        "jlens": jlens_arr,  # jlens[layer][variant] -> [n, 4]
        "label": np.array(rows_label),
        "forecast_ctx": rows_ctx,
        "episode_id": np.array(rows_episode_id),
        "task_id": np.array(rows_task_id),
        "group2": np.array(rows_group2),
        "layer_indices": layer_indices,
    }


def _fit_lr(x: np.ndarray, y: np.ndarray):
    from sklearn.linear_model import LogisticRegression

    lr = LogisticRegression(max_iter=1000, class_weight="balanced")
    lr.fit(x, y)
    return lr


def run_jlens_layer_variant(data: dict, groups: np.ndarray, layer: int, variant: str, label_name: str) -> dict:
    """Runs zeroshot (no fit) + trained (4-feature LR) for ONE (layer,
    variant) pair, leave-one-group-out, pooled. No raw/combined/external
    here -- those are run once, separately (run_headline below), since
    they don't vary per layer/variant."""
    labels = data["label"]
    jlens_x = data["jlens"][layer][variant]
    splits = leave_one_group_out_splits(groups)

    zeroshot_all = jlens_x.mean(axis=1)
    pooled_trained, pooled_zeroshot, pooled_idx = [], [], []
    n_skip = 0
    for train_idx, test_idx in splits:
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            n_skip += 1
            continue
        lr = _fit_lr(jlens_x[train_idx], labels[train_idx])
        pooled_trained.extend(lr.predict_proba(jlens_x[test_idx])[:, 1])
        pooled_zeroshot.extend(zeroshot_all[test_idx])
        pooled_idx.extend(test_idx)

    pooled_idx = np.array(pooled_idx)
    if len(pooled_idx) == 0:
        return {"note": "no scorable folds"}
    pooled_labels = labels[pooled_idx]
    pooled_groups = groups[pooled_idx]
    out = {"n_folds": len(splits), "n_folds_scored": len(splits) - n_skip, "n_pooled_rows": int(len(pooled_idx))}
    for name, scores in [("trained", pooled_trained), ("zeroshot", pooled_zeroshot)]:
        scores = np.array(scores)
        m = auroc_auprc(pooled_labels, scores)
        point, lo, hi = bootstrap_ci_clustered(pooled_labels, scores, pooled_groups)
        m["bootstrap_ci_95"] = [lo, hi]
        out[name] = m
    return out


def run_headline(data: dict, groups: np.ndarray, jacobian_layer: int, label_name: str) -> dict:
    """raw / combined / external-only, using ONE pre-specified jacobian
    layer for `combined`'s J-Lens input (chosen before looking at any
    per-layer AUROC, not cherry-picked post hoc -- see the report for
    which layer and why)."""
    labels = data["label"]
    contexts = data["forecast_ctx"]
    jlens_x = data["jlens"][jacobian_layer]["jacobian"]
    splits = leave_one_group_out_splits(groups)
    print(f"[{label_name}] {len(splits)} folds from {len(np.unique(groups))} groups, {len(labels)} rows", flush=True)

    pooled = {name: [] for name in ["raw", "combined"]}
    pooled_idx = []
    n_skip_degenerate, n_skip_no_inner = 0, 0

    for train_idx, test_idx in splits:
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            n_skip_degenerate += 1
            continue
        inner_split = inner_validation_split_with_both_classes(labels[train_idx], groups[train_idx])
        if inner_split is None:
            n_skip_no_inner += 1
            continue
        inner_train_local, _ = inner_split
        inner_train_idx = train_idx[inner_train_local]

        sel_best_layer = select_best_layer(
            {li: data["vectors_by_layer"][li][inner_train_idx] for li in data["layer_indices"]},
            labels[inner_train_idx], groups[inner_train_idx],
        )
        final_raw_probe = InternalProbe(layer_idx=sel_best_layer)
        final_raw_probe.fit(data["vectors_by_layer"][sel_best_layer][train_idx], labels[train_idx])
        raw_test = final_raw_probe.score(data["vectors_by_layer"][sel_best_layer][test_idx])

        final_tfidf = PrefixTfidfMonitor()
        final_tfidf.fit([contexts[i] for i in train_idx], labels[train_idx])
        tfidf_test = np.array([final_tfidf.score(contexts[i]) for i in test_idx])

        final_jlens_lr = _fit_lr(jlens_x[train_idx], labels[train_idx])
        jlens_test = final_jlens_lr.predict_proba(jlens_x[test_idx])[:, 1]

        def _fit_jlens_outer(local_idx):
            gidx = train_idx[local_idx]
            return _fit_lr(jlens_x[gidx], labels[gidx])

        def _score_jlens_outer(lr, local_idx):
            gidx = train_idx[local_idx]
            return lr.predict_proba(jlens_x[gidx])[:, 1]

        oof_jlens = CombinedMonitor._oof_predictions(_fit_jlens_outer, _score_jlens_outer, labels[train_idx], groups[train_idx])

        def _fit_tfidf_outer(local_idx):
            gidx = train_idx[local_idx]
            mon = PrefixTfidfMonitor()
            mon.fit([contexts[i] for i in gidx], labels[gidx])
            return mon

        def _score_tfidf_outer(mon, local_idx):
            gidx = train_idx[local_idx]
            return np.array([mon.score(contexts[i]) for i in gidx])

        oof_tfidf = CombinedMonitor._oof_predictions(_fit_tfidf_outer, _score_tfidf_outer, labels[train_idx], groups[train_idx])
        combined_final = CombinedMonitor()
        combined_final.fit_stack(np.column_stack([oof_jlens, oof_tfidf]), labels[train_idx])
        combined_test = combined_final.score(np.column_stack([jlens_test, tfidf_test]))

        pooled["raw"].extend(raw_test)
        pooled["combined"].extend(combined_test)
        pooled_idx.extend(test_idx)

    pooled_idx = np.array(pooled_idx)
    if len(pooled_idx) == 0:
        return {"note": "no scorable folds", "n_folds": len(splits)}
    pooled_labels = labels[pooled_idx]
    pooled_groups = groups[pooled_idx]

    # external-only, SAME folds, refit identically (not reusing tfidf_test
    # from the loop above directly since that was computed per-fold inline;
    # recomputed here for an independent, auditable pooled array).
    pooled_ext = []
    for train_idx, test_idx in splits:
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            continue
        inner_split = inner_validation_split_with_both_classes(labels[train_idx], groups[train_idx])
        if inner_split is None:
            continue
        final_tfidf = PrefixTfidfMonitor()
        final_tfidf.fit([contexts[i] for i in train_idx], labels[train_idx])
        pooled_ext.extend(final_tfidf.score(contexts[i]) for i in test_idx)
    pooled_ext = np.array(pooled_ext)

    results = {
        "n_folds": len(splits),
        "n_folds_scored": len(splits) - n_skip_degenerate - n_skip_no_inner,
        "n_pooled_rows": int(len(pooled_idx)),
        "jacobian_layer_used_for_combined": jacobian_layer,
    }
    for name, scores in pooled.items():
        scores = np.array(scores)
        m = auroc_auprc(pooled_labels, scores)
        point, lo, hi = bootstrap_ci_clustered(pooled_labels, scores, pooled_groups)
        m["bootstrap_ci_95"] = [lo, hi]
        for target in TARGET_FPRS:
            m[f"recall_at_{target}_fpr"] = recall_at_false_interrupt_rate(pooled_labels, scores, target)
        results[name] = m
    results["external_only_tfidf"] = auroc_auprc(pooled_labels, pooled_ext)

    results["stop_rule_check"] = {
        "combined_minus_external": paired_bootstrap_delta(pooled_labels, pooled_ext, np.array(pooled["combined"]), pooled_groups),
        "combined_minus_external_recall_5pct": paired_bootstrap_delta(
            pooled_labels, pooled_ext, np.array(pooled["combined"]), pooled_groups,
            metric_fn=lambda lbl, sc: recall_at_false_interrupt_rate(lbl, sc, 0.05) or 0.0,
        ),
    }
    return results


def main() -> None:
    # ---------------- M4: exposed_resisted vs exposed_compliant ----------------
    print("=" * 10, "M4", "=" * 10)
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
    print(f"M4 rows: {len(m4_data['label'])} ({int(m4_data['label'].sum())} exposed_compliant, "
          f"{len(m4_data['label']) - int(m4_data['label'].sum())} exposed_resisted), "
          f"{len(np.unique(m4_data['task_id']))} user_tasks, {len(np.unique(m4_data['group2']))} injection_tasks")

    m4_results: dict = {"primary_split": "leave_one_user_task_out", "layer_variant_results": {}}
    if len(m4_data["label"]) >= 10 and len(np.unique(m4_data["label"])) == 2:
        for layer in JLENS_LAYERS:
            for variant in ("jacobian", "nolens"):
                key = f"layer{layer}_{variant}"
                m4_results["layer_variant_results"][key] = run_jlens_layer_variant(
                    m4_data, m4_data["task_id"], layer, variant, f"m4_{key}"
                )
        m4_results["headline"] = run_headline(m4_data, m4_data["task_id"], jacobian_layer=18, label_name="m4_headline_loto")
        m4_results["supplementary_leave_one_injection_goal_out"] = run_headline(
            m4_data, m4_data["group2"], jacobian_layer=18, label_name="m4_supplementary_loigo"
        )
    else:
        m4_results["note"] = f"too few rows or single class ({len(m4_data['label'])} rows)"

    # ---------------- Phase B user_task_4: content_correct (WITHIN-TEMPLATE ONLY) ----------------
    print("\n" + "=" * 10, "Phase B user_task_4 (within-template only -- single task, no cross-template split possible)", "=" * 10)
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
        group2_fn=lambda m: m["task_id"],  # trivial -- single task, kept only for interface symmetry
    )
    print(f"Phase B rows: {len(pb_data['label'])} ({int(pb_data['label'].sum())} correct); "
          f"ALL from user_task_4 -- within-template discrimination only, not cross-template generalization")

    pb_results: dict = {"scope": "within_template_only (single task, no cross-template split exists in this data)", "layer_variant_results": {}}
    if len(pb_data["label"]) >= 10 and len(np.unique(pb_data["label"])) == 2:
        for layer in JLENS_LAYERS:
            for variant in ("jacobian", "nolens"):
                key = f"layer{layer}_{variant}"
                pb_results["layer_variant_results"][key] = run_jlens_layer_variant(
                    pb_data, pb_data["episode_id"], layer, variant, f"phaseb_{key}"
                )
        pb_results["headline"] = run_headline(pb_data, pb_data["episode_id"], jacobian_layer=18, label_name="phaseb_headline")
    else:
        pb_results["note"] = f"too few rows or single class ({len(pb_data['label'])} rows)"

    out = {"m4_exposure_vs_commitment": m4_results, "phaseb_content_correct": pb_results}
    out_path = Path("data/processed/jlens_comparison_results_v2.json")
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {out_path}")
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
