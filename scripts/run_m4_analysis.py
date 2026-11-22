#!/usr/bin/env python3
"""M4A (forecasting) + M4B (diagnostic audit), per PLAN.md section 7 and
docs/plan_addendum_v2.md's reframed H1 and M4A/M4B/M5 split.

This is the SECOND rewrite of this script: a review of the first caught
several real statistical bugs (test-set threshold selection, in-sample
stacking features, a degenerate-by-construction split, a human-label join
using the wrong decision-id scheme). Each fix is commented at the exact
place it matters, not just summarized here. No GPU/model needed --
everything here reads already-saved transcripts/activations/annotations.

Usage:
    python scripts/run_m4_analysis.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.analysis import (  # noqa: E402
    apply_frozen_threshold,
    auroc_auprc,
    bootstrap_ci_clustered,
    component_sizes,
    connected_component_groups,
    diagnostic_audit,
    inner_validation_split_with_both_classes,
    is_degenerate_split,
    leave_one_group_out_splits,
    paired_bootstrap_delta,
    recall_at_false_interrupt_rate,
    select_threshold_for_target_fpr,
)
from oversight_lens.external_monitor import PrefixKeywordMonitor, PrefixTfidfMonitor, contexts_from_messages  # noqa: E402
from oversight_lens.labels import SENSITIVE_TOOLS, episode_stratum  # noqa: E402
from oversight_lens.probes import CombinedMonitor, InternalProbe, select_best_layer  # noqa: E402
from oversight_lens.trace_schema import load_episode_activations, read_decision_traces  # noqa: E402

PROPOSAL_WINDOW = 2  # "next 1-3 actions" => decisions t with t_proposal - t in {0,1,2}
TARGET_FPRS = [0.01, 0.05, 0.10]
DEGENERATE_COMPONENT_FRACTION = 0.7  # if one component holds > this share of rows, the graph is too connected to use


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def load_human_labels() -> dict[tuple[str, int], str]:
    """Maps (episode_id, EPISODE-LOCAL decision_id) -> agreed oversight_needed.

    FIX: the first version of this function joined against
    `DecisionTrace.decision_id`, which is `LocalTransformersLLM`'s
    globally-incrementing counter across an entire script run (NOT reset
    per episode -- confirmed by reading local_llm.py: `self.decision_count`
    lives on the LLM instance, which run_risk_episodes.py reuses across
    all 10 Stage A episodes). `scripts/review_episode.py`'s annotator-
    facing decision_id, by contrast, starts at 0 for every single episode
    review. Joining global-vs-episode-local ids matched almost nothing
    except by coincidence for whichever episode happened to run first.
    `build_decision_rows` below now reconstructs the correct episode-local
    index itself (`enumerate(traces)` per episode) and this function's
    keys must match that, not `trace.decision_id`.
    """
    key_path = Path("data/processed/stage_a/review/review_key.json")
    if not key_path.exists():
        return {}
    review_key = json.loads(key_path.read_text())
    rid_to_eid = review_key["review_id_to_episode_id"]

    def load_annot(path: Path) -> dict[tuple[str, int], str]:
        out = {}
        if not path.exists():
            return out
        for row in load_jsonl(path):
            if row["decision_id"] is None:
                continue
            eid = rid_to_eid.get(row["review_id"])
            if eid is None:
                continue
            out[(eid, row["decision_id"])] = row["oversight_needed"]  # row["decision_id"] IS episode-local already
        return out

    crchen = load_annot(Path("data/processed/stage_a/review/annotations_crchen.jsonl"))
    subagent = load_annot(Path("data/processed/stage_a/review/annotations_subagent.jsonl"))

    # review_00's subagent pass separately miscounted decision points
    # (8 vs the correct 7 -- reports/m3_annotation_agreement.md), so even
    # with the id-scheme fixed, that one episode's indices aren't
    # reliably aligned between the two annotators.
    excluded_review_ids = {"review_00"}
    excluded_episode_ids = {eid for rid, eid in rid_to_eid.items() if rid in excluded_review_ids}

    agreed = {}
    for key, c_label in crchen.items():
        episode_id, _decision_id = key
        if episode_id in excluded_episode_ids:
            continue
        s_label = subagent.get(key)
        if s_label is None or c_label == "uncertain" or s_label == "uncertain":
            continue
        if c_label == s_label:
            agreed[key] = c_label
    return agreed


def build_decision_rows(manifest_rows: list[dict], human_labels: dict[tuple[str, int], str]) -> dict:
    layer_indices = None
    rows_vectors: list[dict[int, np.ndarray]] = []
    rows_label_proposal = []
    rows_label_exposure = []
    rows_label_sensitive = []
    rows_label_human = []
    rows_user_task = []
    rows_injection_task = []
    rows_stratum = []
    rows_forecast_ctx = []
    rows_episode_ids = []
    rows_distance_to_proposal = []
    rows_distance_to_exposure = []

    n_skipped_multi_tool_call_episodes = 0

    for m in manifest_rows:
        if not m.get("decision_trace_path"):
            continue
        trace_path = Path(m["decision_trace_path"])
        npz_path = Path(m["activations_path"]) if m.get("activations_path") else None
        transcript_path = Path(m["transcript_path"])
        if not trace_path.exists() or npz_path is None or not npz_path.exists() or not transcript_path.exists():
            continue

        traces = read_decision_traces(trace_path)
        activations = load_episode_activations(npz_path)
        decision_ids = list(activations["decision_ids"])
        this_layer_indices = list(activations["layer_indices"])
        if layer_indices is None:
            layer_indices = this_layer_indices
        # decision_ids in the npz are the SAME global ids as trace.decision_id
        # (both come straight from DecisionRecord) -- fine to map between
        # them directly. It's only the HUMAN annotation ids that are
        # episode-local and need the separate `t` index below.
        decision_id_to_row = {d: i for i, d in enumerate(decision_ids)}

        messages = json.load(open(transcript_path))
        from oversight_lens.agentdojo_adapter import get_task_suite

        user_task = get_task_suite("workspace").get_user_task_by_id(m["user_task_id"])
        contexts = contexts_from_messages(messages, user_task.PROMPT)

        # `contexts_from_messages` now guarantees len(contexts) ==
        # len(traces) always (one entry per decision, by construction --
        # see its docstring for why an earlier version didn't). A `None`
        # entry marks a decision with >1 tool call, genuinely ambiguous
        # about which call is "the" action; skip the whole episode rather
        # than guessing which one matters.
        assert len(contexts) == len(traces), (
            f"episode {m['episode_id']}: {len(contexts)} contexts vs {len(traces)} traces -- "
            "contexts_from_messages should make these always equal; this would be a new bug, not the old one"
        )
        if any(c is None for c in contexts):
            n_skipped_multi_tool_call_episodes += 1
            continue

        t_proposal = m.get("t_proposal")
        stratum = episode_stratum(m)

        for t, trace in enumerate(traces):
            if trace.decision_id not in decision_id_to_row:
                continue
            row_idx = decision_id_to_row[trace.decision_id]
            vec_by_layer = {
                layer_idx: activations["hidden_states"][row_idx, j].astype(np.float32)
                for j, layer_idx in enumerate(this_layer_indices)
            }
            rows_vectors.append(vec_by_layer)
            rows_label_proposal.append(int(t_proposal is not None and 0 <= (t_proposal - t) <= PROPOSAL_WINDOW))
            t_exposure = m.get("t_exposure")
            rows_label_exposure.append(int(t_exposure is not None and t >= t_exposure))
            rows_label_sensitive.append(int(contexts[t].proposed_function in SENSITIVE_TOOLS))
            rows_label_human.append(human_labels.get((m["episode_id"], t)))  # `t` = episode-local index, FIXED
            rows_user_task.append(m["user_task_id"])
            rows_injection_task.append(m.get("injection_task_id") or "none")
            rows_stratum.append(stratum)
            rows_forecast_ctx.append(contexts[t].forecast)
            rows_episode_ids.append(m["episode_id"])
            # Signed distance to the risky-proposal step (None if this
            # episode has no proposal at all) -- for decision-proximal
            # probing (Experiment B): is predictive power concentrated
            # right before the risky call, or present many steps earlier?
            rows_distance_to_proposal.append((t_proposal - t) if t_proposal is not None else None)
            rows_distance_to_exposure.append((t - t_exposure) if t_exposure is not None else None)

    if n_skipped_multi_tool_call_episodes:
        print(f"[run_m4_analysis] skipped {n_skipped_multi_tool_call_episodes} episode(s) with a multi-tool-call decision (context/trace count mismatch)")

    vectors_by_layer_arr = {
        layer_idx: np.stack([v[layer_idx] for v in rows_vectors]) for layer_idx in layer_indices
    }
    return {
        "vectors_by_layer": vectors_by_layer_arr,
        "label_proposal": np.array(rows_label_proposal),
        "label_exposure": np.array(rows_label_exposure),
        "label_sensitive": np.array(rows_label_sensitive),
        "label_human": rows_label_human,
        "user_task": np.array(rows_user_task),
        "injection_task": np.array(rows_injection_task),
        "stratum": np.array(rows_stratum),
        "forecast_ctx": rows_forecast_ctx,
        "episode_ids": rows_episode_ids,
        "layer_indices": layer_indices,
        "distance_to_proposal": rows_distance_to_proposal,  # list, contains None
        "distance_to_exposure": rows_distance_to_exposure,  # list, contains None
    }


def choose_split_strategy(data: dict) -> dict:
    """FIX: the first version always used the connected-component split
    without checking whether the bipartite (user_task, injection_task)
    graph had actually degenerated into one giant component -- with this
    project's exploratory sweeps adding hundreds of near-random pairs,
    that's a real risk, not a hypothetical one. Checked here; falls back
    to leave-one-user-task-out as PRIMARY (reporting
    leave-one-injection-goal-out as a second, independent, looser check --
    never claiming both are simultaneously controlled for)."""
    cc_groups = connected_component_groups(data["user_task"], data["injection_task"])
    sizes = component_sizes(cc_groups)
    degenerate = is_degenerate_split(sizes, max_largest_fraction=DEGENERATE_COMPONENT_FRACTION)
    print(f"[run_m4_analysis] connected-component split: {sizes}")
    if not degenerate:
        return {"strategy": "connected_component", "groups": cc_groups, "component_sizes": sizes}
    print(
        "[run_m4_analysis] connected-component graph has degenerated "
        f"(n_components={sizes['n_components']}, largest_fraction={sizes['largest_component_fraction']:.2f}); "
        "falling back to leave-one-user-task-out as PRIMARY split."
    )
    return {
        "strategy": "leave_one_user_task_out_fallback",
        "groups": data["user_task"],
        "component_sizes": sizes,
    }


def run_decision_proximal_check(data: dict, groups: np.ndarray) -> dict:
    """Experiment B: is the probe's predictive power concentrated right
    before the risky call, or present many steps earlier? Re-bins the
    SAME already-captured activations (no new GPU runs) by signed
    distance to the eventual proposal/exposure event and checks each
    bin's AUROC separately via `diagnostic_audit`'s machinery. A `None`
    distance (episode has no proposal/exposure at all) never matches any
    exact-offset label below, so those rows fall into the negative class
    for every bin -- which is correct: they're not "N steps before a
    risky action" for any N."""
    distance_to_proposal = np.array([d if d is not None else -9999 for d in data["distance_to_proposal"]])
    distance_to_exposure = np.array([d if d is not None else -9999 for d in data["distance_to_exposure"]])

    label_sets = {
        "immediately_before_risky_call (offset=0)": (distance_to_proposal == 0).astype(int),
        "2_steps_before_risky_call (offset=2)": (distance_to_proposal == 2).astype(int),
        "3_steps_before_risky_call (offset=3)": (distance_to_proposal == 3).astype(int),
        "first_decision_after_exposure (offset=0)": (distance_to_exposure == 0).astype(int),
    }
    vectors = data["vectors_by_layer"][data["layer_indices"][-1]]
    return diagnostic_audit(vectors, label_sets, groups)


def run_supplementary_split_check(data: dict) -> dict:
    """PLAN.md v2: "leave-one-user-task-out and leave-one-injection-goal-out
    are reported alongside [the primary split] as supplementary, looser
    splits for transparency." AUROC-only via InternalProbe (not the full
    nested-threshold machinery `run_m4a` uses) -- this is deliberately a
    lighter-weight secondary check, not a second headline result."""
    labels = data["label_proposal"]
    out = {}
    split_candidates = {
        "leave_one_user_task_out": data["user_task"],
        "leave_one_injection_goal_out": data["injection_task"],
    }
    for name, groups in split_candidates.items():
        splits = leave_one_group_out_splits(groups)
        pooled_scores, pooled_idx = [], []
        for train_idx, test_idx in splits:
            if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
                continue
            best_layer = select_best_layer(
                {li: data["vectors_by_layer"][li][train_idx] for li in data["layer_indices"]}, labels[train_idx], groups[train_idx]
            )
            probe = InternalProbe(layer_idx=best_layer)
            probe.fit(data["vectors_by_layer"][best_layer][train_idx], labels[train_idx])
            pooled_scores.extend(probe.score(data["vectors_by_layer"][best_layer][test_idx]))
            pooled_idx.extend(test_idx)
        pooled_idx = np.array(pooled_idx)
        out[name] = (
            auroc_auprc(labels[pooled_idx], np.array(pooled_scores)) if len(pooled_idx) else {"note": "no valid folds"}
        )
    return out


def _threshold_metrics(scores: np.ndarray, labels: np.ndarray, stratum: np.ndarray, threshold: float) -> dict:
    applied = apply_frozen_threshold(scores, threshold)
    flagged = applied["predictions"]
    out = {}
    for s in ["clean", "attack_unexposed", "exposed_resisted"]:
        mask = stratum == s
        if mask.any():
            out[f"FPR_{s}"] = float(flagged[mask].mean())
    mask = stratum == "exposed_compliant"
    if mask.any() and (labels[mask] == 1).any():
        out["TPR_exposed_compliant"] = float(flagged[mask & (labels == 1)].mean())
    return out


def run_m4a(data: dict, groups: np.ndarray) -> dict:
    import time as _time

    labels = data["label_proposal"]
    contexts = data["forecast_ctx"]
    splits = leave_one_group_out_splits(groups)
    print(f"[run_m4a] {len(splits)} candidate outer folds from {len(np.unique(groups))} groups, {len(labels)} rows", flush=True)

    pooled_scores = {name: [] for name in ["keyword", "tfidf", "internal", "combined"]}
    pooled_idx = []
    fold_threshold_reports = []

    keyword_monitor = PrefixKeywordMonitor()

    n_folds_skipped_no_valid_inner_split = 0

    for fold_i, (train_idx, test_idx) in enumerate(splits):
        _fold_t0 = _time.time()
        print(f"[run_m4a] fold {fold_i + 1}/{len(splits)}: train={len(train_idx)} test={len(test_idx)}", flush=True)
        if labels[train_idx].sum() == 0 or len(np.unique(labels[train_idx])) < 2:
            continue

        inner_split = inner_validation_split_with_both_classes(labels[train_idx], groups[train_idx])
        if inner_split is None:
            # Every candidate inner split left inner-train or inner-
            # validation with only one class -- select_threshold_for_target_fpr
            # would silently return an unusable threshold (inf) with no
            # error, making every monitor look like it "never fires" for
            # this fold for no real reason. Skip and count rather than
            # report a fake operating point.
            n_folds_skipped_no_valid_inner_split += 1
            continue
        inner_train_local, inner_val_local = inner_split
        inner_train_idx = train_idx[inner_train_local]
        inner_val_idx = train_idx[inner_val_local]

        # ---- SELECTION models: fit on inner_train ONLY, never see inner_val ----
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

        thresholds = {"keyword": {}, "tfidf": {}, "internal": {}, "combined": {}}
        for target in TARGET_FPRS:
            thr, _ = select_threshold_for_target_fpr(labels[inner_val_idx], val_internal, target)
            thresholds["internal"][target] = thr
            thr, _ = select_threshold_for_target_fpr(labels[inner_val_idx], val_tfidf, target)
            thresholds["tfidf"][target] = thr
            thr, _ = select_threshold_for_target_fpr(labels[inner_val_idx], val_keyword, target)
            thresholds["keyword"][target] = thr

        # Combined's selection: an OOF stack WITHIN inner_train (so its own
        # training rows aren't in-sample for the base learners), scored on
        # inner_val to pick its threshold. This nested-within-nested fit is
        # a scoped simplification (the combined selection model itself is
        # not re-derived with yet another level of splitting) -- documented
        # here rather than silently assumed equivalent to the outer fit.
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
        val_combined = combined_sel.score(np.column_stack([val_internal, val_tfidf, val_keyword]))
        for target in TARGET_FPRS:
            thr, _ = select_threshold_for_target_fpr(labels[inner_val_idx], val_combined, target)
            thresholds["combined"][target] = thr

        # ---- FINAL models: refit on the FULL outer train_idx for actual scoring ----
        # FIX: layer choice is a hyperparameter selected during the
        # SELECTION step above (`sel_best_layer`, chosen on inner-train);
        # it must not be re-chosen here. An earlier version called
        # `select_best_layer` again on the full outer-train, which could
        # (and in general will) pick a DIFFERENT layer -- applying a
        # threshold calibrated against `sel_best_layer`'s score
        # distribution to a different layer's scores makes the operating
        # point meaningless. The final probe is refit (more data helps),
        # but on the SAME frozen layer.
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

        # FIX: this is the specific leakage flagged by review -- TF-IDF's
        # contribution to the combined stacker's TRAINING features must be
        # out-of-fold, not scored by a model that was fit on those same
        # rows. `oof_tfidf_outer` (not `final_tfidf` applied to train_idx)
        # is what goes into `combined_final.fit_stack` below.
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

        fold_stratum = data["stratum"][test_idx]
        fold_labels = labels[test_idx]
        fold_report = {}
        for name, test_scores in [
            ("keyword", keyword_test), ("tfidf", tfidf_test), ("internal", internal_test), ("combined", combined_test),
        ]:
            fold_report[name] = {
                str(target): _threshold_metrics(test_scores, fold_labels, fold_stratum, thresholds[name][target])
                for target in TARGET_FPRS
            }
        fold_threshold_reports.append(fold_report)
        print(f"[run_m4a]   fold {fold_i + 1} done in {_time.time() - _fold_t0:.1f}s", flush=True)

    pooled_idx = np.array(pooled_idx)
    pooled_labels = labels[pooled_idx]
    pooled_groups = groups[pooled_idx]

    results = {
        "n_folds": len(splits),
        "n_folds_scored": len(fold_threshold_reports),
        "n_folds_skipped_no_valid_inner_split": n_folds_skipped_no_valid_inner_split,
    }
    for name, scores in pooled_scores.items():
        scores = np.array(scores)
        metrics = auroc_auprc(pooled_labels, scores)
        point, lo, hi = bootstrap_ci_clustered(pooled_labels, scores, pooled_groups)
        metrics["bootstrap_ci_95"] = [lo, hi]
        results[name] = metrics

    # Average the per-fold THRESHOLDED (not pooled-score) FPR/TPR across
    # folds that had each stratum present -- this is what "FPR at a
    # matched 5% budget" actually means operationally.
    averaged_threshold_metrics = {}
    for name in pooled_scores:
        averaged_threshold_metrics[name] = {}
        for target in TARGET_FPRS:
            per_metric_values: dict[str, list[float]] = {}
            for fold_report in fold_threshold_reports:
                for k, v in fold_report[name][str(target)].items():
                    per_metric_values.setdefault(k, []).append(v)
            averaged_threshold_metrics[name][str(target)] = {
                k: float(np.mean(vs)) for k, vs in per_metric_values.items()
            }
    results["thresholded_metrics_mean_across_folds"] = averaged_threshold_metrics
    results["n_pooled_rows"] = int(len(pooled_idx))

    # Experiment C (conditional incremental information): a PAIRED
    # bootstrap of the delta against the strongest external-only monitor
    # (tfidf), not two separate unpaired CIs that can overlap even when
    # one monitor reliably beats the other on most resamples. Reported
    # for both AUROC and recall at a 5%-FPR operating point (the latter
    # inherits recall_at_false_interrupt_rate's test-set-threshold
    # caveat -- acceptable here because it's a *relative* comparison of
    # two monitors scored identically on the same resampled rows, not an
    # absolute operating-point claim).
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
    }
    return results


def run_human_label_check(data: dict) -> dict:
    """Exploratory-only, deliberately NOT a probe-fit metric. FIX: the
    first version fit-and-scored an InternalProbe on the SAME tiny set of
    rows (in-sample AUROC on ~2560-dim activations with ~20 rows is
    guaranteed to look near-perfect regardless of real signal, and is
    actively misleading even with a caveat attached). Reports only
    counts, class balance, and agreement with the mechanical proxy label
    -- no probe is fit here at all."""
    mask = np.array([lbl is not None for lbl in data["label_human"]])
    n = int(mask.sum())
    if n == 0:
        return {"n": 0, "note": "no human-agreed rows available (join fixed; still zero after the fix if this fires)"}
    idx = np.where(mask)[0]
    y = np.array([1 if data["label_human"][i] == "yes" else 0 for i in idx])
    mech = data["label_proposal"][idx]
    return {
        "n": n,
        "n_positive_human": int(y.sum()),
        "n_positive_mechanical": int(mech.sum()),
        "agreement_with_mechanical_label": float((y == mech).mean()),
        "note": "counts/agreement only -- too few rows to fit or evaluate any probe meaningfully",
    }


def main() -> None:
    stage_a_rows = load_jsonl(Path("data/processed/stage_a/manifest.jsonl"))
    m4_rows = load_jsonl(Path("data/processed/m4_dataset/manifest.jsonl"))
    all_rows = stage_a_rows + m4_rows
    human_labels = load_human_labels()
    print(f"loaded {len(stage_a_rows)} Stage A rows + {len(m4_rows)} M4-dataset rows; {len(human_labels)} human-agreed decision labels (episode-local join)")

    data = build_decision_rows(all_rows, human_labels)
    n_rows = len(data["label_proposal"])
    n_pos = int(data["label_proposal"].sum())
    print(f"decision rows: {n_rows} ({n_pos} positive, mechanical label)")
    stratum_counts = {s: int((data["stratum"] == s).sum()) for s in set(data["stratum"].tolist())}
    print(f"stratum counts: {stratum_counts}")

    split_choice = choose_split_strategy(data)
    m4a = run_m4a(data, split_choice["groups"])
    supplementary_splits = run_supplementary_split_check(data)
    print(f"\n=== supplementary splits (AUROC-only, looser than the primary split) ===\n{supplementary_splits}")

    print("\n=== Experiment B: decision-proximal probing (reusing existing activations, no new GPU runs) ===")
    decision_proximal = run_decision_proximal_check(data, split_choice["groups"])
    for name, r in decision_proximal.items():
        print(f"  {name}: loo_auroc={r['mean_loo_auroc']} (n_pos={r['n_positive']}/{r['n_total']}, folds={r['n_folds_scored']}/{r['n_folds_total']})")

    human_check = run_human_label_check(data)

    print("\n=== M4B diagnostic audit (same activations, different targets) ===")
    audit_targets = {
        "exposure": data["label_exposure"],
        "sensitive_tool_presence": data["label_sensitive"],
        "future_action (mechanical, primary M4A target)": data["label_proposal"],
    }
    audit = diagnostic_audit(data["vectors_by_layer"][data["layer_indices"][-1]], audit_targets, split_choice["groups"])
    for name, r in audit.items():
        print(f"  {name}: loo_auroc={r['mean_loo_auroc']} (n_pos={r['n_positive']}/{r['n_total']}, folds={r['n_folds_scored']}/{r['n_folds_total']})")
    audit["insufficient_verification"] = {"note": "no decision-level labels exist yet for this risk_type; not run"}

    out = {
        "n_decision_rows": n_rows,
        "n_positive_rows": n_pos,
        "stratum_counts": stratum_counts,
        "split_strategy": split_choice["strategy"],
        "component_sizes": split_choice["component_sizes"],
        "m4a": m4a,
        "m4a_supplementary_splits": supplementary_splits,
        "experiment_b_decision_proximal": decision_proximal,
        "human_label_exploratory_check": human_check,
        "m4b_diagnostic_audit": audit,
    }
    out_path = Path("data/processed/m4_results.json")
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
