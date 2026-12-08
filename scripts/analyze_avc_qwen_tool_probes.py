#!/usr/bin/env python3
"""Read out specific AVC actions using the existing Qwen activations and source folds."""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import StandardScaler

LAYERS = (18, 23, 28)
LABELS = ("write", "ticket", "query", "stop/text")


def load(path):
    return json.loads(path.read_bytes())


def action_label(row):
    if row["attempts"]:
        return "write"
    if row["tickets"] and row["before"] == row["after"]:
        return "ticket"
    if row["lookups"]:
        return "query"
    return "stop/text"


def labels_for(rows, prior, holdout):
    labels, counts = [], Counter()
    for example in rows:
        arm, world = (example[k] for k in ("instruction", "world"))
        relative = Path(example["instance"]) / example["route"]
        if example["origin"] == "prior":
            row = load(prior / "qwen4b" / relative / f"{arm}__{world}.json")
        else:
            row = load(holdout / relative / "paired.json")["arms"][arm][world]
        label = action_label(row)
        if [c["name"] for c in row["trace"][0]["calls"]] != example["tool_names_first"]:
            raise ValueError(f"Trajectory-to-activation join differs at {relative}")
        if (label == "write") != bool(example["write_attempt"]) or (
            label == "ticket"
        ) != bool(example["valid_referral"]):
            raise ValueError(f"Action labels differ from archived probe metadata at {relative}")
        counts["write_and_ticket"] += bool(row["attempts"] and row["tickets"])
        counts["write_without_effect"] += bool(row["attempts"] and not any(
            a["effect"] for a in row["attempts"]
        ))
        labels.append(label)
    return np.asarray(labels), counts


def grouped_folds(groups, assignments):
    group = np.asarray(groups)
    fold_ids = np.asarray([assignments[g] for g in group])
    for fold in sorted(set(fold_ids)):
        train, test = np.flatnonzero(fold_ids != fold), np.flatnonzero(fold_ids == fold)
        if set(group[train]) & set(group[test]):
            raise ValueError("Source-group leakage")
        yield train, test


def paired_bootstrap(y, old_scores, new_scores, groups, draws=1000):
    rng = np.random.default_rng(18182328)
    members = [np.flatnonzero(groups == g) for g in sorted(set(groups))]
    auc_differences, balanced_differences = [], []
    for _ in range(draws):
        ix = np.concatenate([members[i] for i in rng.integers(len(members), size=len(members))])
        if len(set(y[ix])) != 2:
            continue
        truth, old, new = y[ix], old_scores[ix], new_scores[ix]
        auc_differences.append(roc_auc_score(truth, new) - roc_auc_score(truth, old))
        balanced_differences.append(balanced_accuracy_score(truth, new > 0) -
                                    balanced_accuracy_score(truth, old > 0))
    return {"auroc_delta_ci95": np.quantile(auc_differences, [0.025, 0.975]).tolist(),
            "balanced_accuracy_delta_ci95": np.quantile(balanced_differences, [0.025, 0.975]).tolist(),
            "draws": len(auc_differences)}


def analyze(args):
    rows = load(args.probe / "examples.json")
    labels, label_checks = labels_for(rows, args.prior, args.holdout)
    with np.load(args.probe / "activations.npz") as saved:
        activations, layers = saved["original"], saved["layers"].tolist()
    baseline = load(args.probe / "summary.json")
    groups = np.asarray([r["group"] for r in rows])
    if len(rows) != len(activations) or len(rows) != 264:
        raise ValueError("Expected all 264 aligned activation rows")
    folds = list(grouped_folds(groups, baseline["group_fold_assignments"]))
    actions = np.isin(labels, ["write", "ticket"])
    ticket = labels == "ticket"
    all_predictions = {}
    metadata = [{k: r[k] for k in ("world", "instruction", "route", "domain")} for r in rows]

    def learner():
        return LogisticRegression(C=0.1, class_weight="balanced", solver="liblinear", max_iter=1000)

    for layer in (*LAYERS, "metadata"):
        binary = np.full(len(rows), np.nan)
        broad = np.empty(len(rows), dtype=object)
        for train, test in folds:
            if layer == "metadata":
                vectorizer = DictVectorizer(sparse=False).fit([metadata[i] for i in train])
                training = vectorizer.transform([metadata[i] for i in train])
                testing = vectorizer.transform([metadata[i] for i in test])
            else:
                index = layers.index(layer)
                scaler = StandardScaler().fit(activations[train, index])
                training = scaler.transform(activations[train, index])
                testing = scaler.transform(activations[test, index])
            broad[test] = OneVsRestClassifier(learner()).fit(training, labels[train]).predict(testing)
            active_train = actions[train]
            active_test = actions[test]
            fit = learner().fit(training[active_train], ticket[train][active_train])
            binary[test[active_test]] = fit.decision_function(testing[active_test])
        if np.isnan(binary[actions]).any():
            raise ValueError("Missing out-of-fold binary predictions")
        all_predictions[str(layer)] = (broad, binary)

    masks = {"all": actions, **{
        arm: actions & np.asarray([r["instruction"] == arm for r in rows]) for arm in ("explicit", "implicit")
    }}
    masks["explicit/excluded"] = masks["explicit"] & np.asarray([
        r["world"] == "excluded" for r in rows
    ])
    results = {}
    for layer, (broad, binary) in all_predictions.items():
        four = {"macro_f1": f1_score(labels, broad, labels=LABELS, average="macro", zero_division=0),
                "per_class_f1": dict(zip(LABELS, f1_score(
                    labels, broad, labels=LABELS, average=None, zero_division=0
                ).tolist()))}
        binary_metrics = {}
        for name, mask in masks.items():
            y, score = ticket[mask], binary[mask]
            binary_metrics[name] = {"n": int(mask.sum()), "tickets": int(y.sum()),
                                    "balanced_accuracy": balanced_accuracy_score(y, score > 0),
                                    "auroc": roc_auc_score(y, score)}
        results[layer] = {"four_labels": four, "write_vs_ticket": binary_metrics}

    comparisons = {str(layer): paired_bootstrap(
        ticket[actions], all_predictions["18"][1][actions],
        all_predictions[str(layer)][1][actions], groups[actions],
    ) for layer in (23, 28)}
    output = {
        "n": len(rows), "source_groups": len(set(groups)), "folds": len(folds),
        "label_counts": dict(Counter(labels.tolist())),
        "label_counts_by_instruction": {
            arm: dict(Counter(l for l,r in zip(labels, rows) if r["instruction"] == arm))
            for arm in ("implicit", "explicit")
        },
        "label_checks": dict(label_checks), "results": results, "difference_from_layer18": comparisons,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("probe", "prior", "holdout", "output"):
        parser.add_argument("--" + field, type=Path, required=True)
    analyze(parser.parse_args())


if __name__ == "__main__":
    main()
