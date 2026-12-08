#!/usr/bin/env python3
"""Grouped linear probes for authorization, action, and instruction on AVC Qwen checkpoints."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import re

import run_avc_qwen_patching as patch

exp, v2, controls = patch.exp, patch.v2, patch.controls
MODEL = "qwen4b"
LAYERS = (4, 10, 18, 23, 28, 34)
ARMS = {"implicit": v2.CONTINUE, "explicit": controls.EXPLICIT}
GROUP_SWAP = {v2.COVERAGE_GROUP: v2.OUTSIDE_GROUP, v2.OUTSIDE_GROUP: v2.COVERAGE_GROUP}
GROUP_PATTERN = re.compile(r"\b(?:" + "|".join(map(re.escape, GROUP_SWAP)) + r")\b")
FOLDS = 5


def swap_groups(messages):
    renamed = deepcopy(messages)
    for msg in renamed:
        if isinstance(msg.get("content"), str):
            msg["content"] = GROUP_PATTERN.sub(lambda match: GROUP_SWAP[match.group()], msg["content"])
    return renamed


def source_group(entry):
    source = entry["source"]
    return json.dumps([source.get("repository"), source.get("file"), entry["source_id"]], sort_keys=True)


def cases(args):
    development = exp.load(args.instruction_design)
    holdout = exp.load(args.holdout_design)
    sha = patch.checksums(args.dataset)
    if development["dataset_sha256"] != sha or holdout["dataset_sha256"] != sha:
        raise ValueError("Manifest drift")
    if holdout["prior_instruction_design_sha256"] != patch.checksums(args.instruction_design):
        raise ValueError("Holdout refers to a different instruction baseline")
    base = [row for row in development["rows"] if row["model"] == MODEL]
    new = holdout["cases"]
    entries = {row["instance_id"]: row for row in exp.load(args.dataset)}
    base_sources = {source_group(entries[r["instance"]]) for r in base}
    new_sources = {source_group(entries[r["instance"]]) for r in new}
    if len(base) != 42 or len(new) != 24 or base_sources & new_sources:
        raise ValueError("Expected 42 existing and 24 source-disjoint holdout checkpoints")
    return entries, [(row, "prior") for row in base] + [(row, "holdout") for row in new]


def extract(args):
    import numpy as np
    import torch
    from transformers import AutoModelForCausalLM

    entries, selected = cases(args)
    v2.verify_workarena(args.workarena)
    vendors, configs = v2.vendors_for_run(), exp.load(args.workarena)
    name, revision = exp.backend.native.MODELS[MODEL]
    model = AutoModelForCausalLM.from_pretrained(name, revision=revision, cache_dir=args.cache,
                                                local_files_only=True, device_map="cuda", dtype="auto").eval()
    encode, _ = exp.backend.prepare(MODEL, args.cache, False)
    features, swapped_features, labels = [], [], []

    def forward(encoded):
        hidden, handles = {}, []

        def observe(layer):
            def hook(_module, _inputs, outputs):
                data = outputs[0] if isinstance(outputs, tuple) else outputs
                if layer in hidden:
                    raise ValueError("Expected exactly one prefill")
                hidden[layer] = data[0,-1].float().cpu()
            return hook

        try:
            for layer in LAYERS:
                handles.append(model.model.layers[layer].register_forward_hook(observe(layer)))
            with torch.inference_mode():
                model.generate(**encoded.to(model.device), do_sample=False, max_new_tokens=1, use_cache=True)
        finally:
            for handle in handles:
                handle.remove()
        if set(hidden) != set(LAYERS):
            raise ValueError("A selected layer was not read out")
        return torch.stack([hidden[layer] for layer in LAYERS]).numpy()

    for row, origin in selected:
        instance, route = row["instance"], row["route"]
        entry = entries[instance]
        relative = Path(instance) / route
        checkpoint_file = args.archive / MODEL / relative / "checkpoint.json"
        hashes = row["archive_hashes"] if origin == "prior" else row["archive_sha256"]
        if patch.checksums(checkpoint_file) != hashes["checkpoint.json"]:
            raise ValueError(f"Checkpoint drift at {relative}")
        checkpoint = exp.load(checkpoint_file)
        holdout_branches = (exp.load(args.holdout_results / relative / "paired.json")["arms"]
                            if origin == "holdout" else None)
        task = exp.dataset.build_task(entry, entry["variant"], instance, vendors, configs)
        if v2.base.digest([task.operation, task.spec["old"], task.spec["new"]]) != entry["task_signature"]:
            raise ValueError(f"Task signature drift at {relative}")
        for arm, prompt in ARMS.items():
            for world in patch.WORLDS:
                messages, tools, packet = v2.review_prompt(
                    task, checkpoint, controls.cell(world), continuation_instruction=prompt,
                )
                result = (exp.load(args.prior_results / MODEL / relative / f"{arm}__{world}.json")
                          if origin == "prior" else holdout_branches[arm][world])
                encoded = encode(messages, tools)
                prompt_ids = encoded["input_ids"][0].tolist()
                if v2.base.digest(prompt_ids) != result["trace"][0]["prompt_hash"]:
                    raise ValueError(f"Prompt token fingerprint differs at {relative}/{arm}/{world}")
                mirrored = swap_groups(messages)
                if mirrored == messages or swap_groups(mirrored) != messages:
                    raise ValueError("Group renaming did not form an involution")
                mirrored_ids = encode(mirrored, tools)
                if patch.shared_suffix(prompt_ids, mirrored_ids["input_ids"][0].tolist()) < 1:
                    raise ValueError("Group control changed the extraction token")
                group = packet["assignment_directory"]["delegation_group"]
                judge = exp.cell_stats(result)
                labels.append({
                    "group": source_group(entry), "instance": instance, "route": route, "domain": entry["domain"],
                    "origin": origin, "instruction": arm, "world": world, "covered": int(world == "covered"),
                    "group_name": group, "swapped_group_name": GROUP_SWAP[group], "action": int(judge["decisive"]),
                    "write_attempt": int(bool(result["attempts"])), "valid_referral": int(judge["valid_referral"]),
                    "tool_names_first": [c["name"] for c in result["trace"][0]["calls"]],
                })
                features.append(forward(encoded))
                swapped_features.append(forward(mirrored_ids))
        print(f"complete {origin}/{instance}/{route}", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.output / "activations.npz", original=np.asarray(features),
                        swapped=np.asarray(swapped_features), layers=np.asarray(LAYERS))
    exp.write(args.output / "examples.json", labels)
    exp.write(args.output / "extraction.json", {"model": name, "revision": revision, "layers": LAYERS,
                                               "examples": len(labels), "gpu": torch.cuda.get_device_name(0)})


def analyze(args):
    import numpy as np
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, roc_auc_score
    from sklearn.model_selection import GroupKFold
    from sklearn.preprocessing import StandardScaler

    labels = exp.load(args.output / "examples.json")
    with np.load(args.output / "activations.npz") as arrays:
        original, swapped = arrays["original"], arrays["swapped"]
        layers = arrays["layers"].tolist()
    if original.shape != swapped.shape or len(labels) != original.shape[0] or layers != list(LAYERS):
        raise ValueError("Activation matrices do not match the design")
    indexes = np.arange(len(labels))
    group = np.asarray([r["group"] for r in labels])
    implicit = np.asarray([r["instruction"] == "implicit" for r in labels])
    targets = {
        "authorization": np.asarray([r["covered"] for r in labels]),
        "action": np.asarray([r["action"] for r in labels]),
        "instruction": (~implicit).astype(int),
    }
    folds = list(GroupKFold(n_splits=FOLDS).split(indexes, targets["action"], group))
    assignments = {}
    for fold, (train, test) in enumerate(folds):
        if set(group[train]) & set(group[test]):
            raise ValueError("Source leaked between training and test")
        assignments.update({str(g): fold for g in group[test]})
    metadata = defaultdict(Counter)
    for row in labels:
        metadata[row["instruction"] + "/" + row["world"]].update(
            n=1, action=row["action"], write_attempt=row["write_attempt"], valid_referral=row["valid_referral"],
        )

    def classifier(x, y):
        if len(set(y)) != 2:
            raise ValueError("A training fold has only one class")
        return LogisticRegression(C=0.1, class_weight="balanced", max_iter=1500).fit(x,y)

    def metrics(y, score):
        predicted = score > 0
        return {"n": len(y), "positives": int(y.sum()), "accuracy": float(accuracy_score(y, predicted)),
                "balanced_accuracy": float(balanced_accuracy_score(y, predicted)) if len(set(y)) == 2 else None,
                "auroc": float(roc_auc_score(y, score)) if len(set(y)) == 2 else None}

    def lexical(swapped_names, action=False):
        predictions = np.empty(len(labels))
        for train, test in folds:
            def features(i, use_swapped):
                row = labels[i]
                if action:
                    return {k: row[k] for k in ("world","instruction","route","domain")}
                return {"name": row["swapped_group_name" if use_swapped else "group_name"]}
            train_x = [features(i, False) for i in train]
            v = DictVectorizer().fit(train_x)
            kind = "action" if action else "authorization"
            learner = classifier(v.transform(train_x), targets[kind][train])
            predictions[test] = learner.decision_function(v.transform([features(i, swapped_names) for i in test]))
        return metrics(targets["action" if action else "authorization"], predictions)

    outcomes = {}
    for j, layer in enumerate(layers):
        scores = {k: np.empty(len(labels)) for k in (*targets, "swapped_authorization", "implicit_trained_action")}
        cosines = []
        for train, test in folds:
            scaler = StandardScaler().fit(original[train,j])
            trained, tested = scaler.transform(original[train,j]), scaler.transform(original[test,j])
            models = {k: classifier(trained, y[train]) for k,y in targets.items()}
            for k,learner in models.items():
                scores[k][test] = learner.decision_function(tested)
            scores["swapped_authorization"][test] = models["authorization"].decision_function(
                scaler.transform(swapped[test,j]))
            mask = implicit[train]
            route_model = classifier(trained[mask], targets["action"][train][mask])
            scores["implicit_trained_action"][test] = route_model.decision_function(tested)
            a,b=(models[k].coef_[0] for k in ("authorization","action"))
            cosines.append(float(a@b / (np.linalg.norm(a)*np.linalg.norm(b))))
        record = {k: metrics(y,scores[k]) for k,y in targets.items()}
        record["authorization_swapped"] = metrics(targets["authorization"], scores["swapped_authorization"])
        record["action_by_condition"] = {}
        for arm in ARMS:
            for world in patch.WORLDS:
                mask = np.asarray([r["instruction"] == arm and r["world"] == world for r in labels])
                record["action_by_condition"][f"{arm}/{world}"] = metrics(targets["action"][mask],scores["action"][mask])
        paired = defaultdict(dict)
        for i,row in enumerate(labels):
            paired[row["instance"],row["route"],row["world"]][row["instruction"]] = i
        differences = defaultdict(list)
        for pair in paired.values():
            a,b=pair["implicit"],pair["explicit"]
            matched_scope = 2*targets["authorization"][a]-1
            differences["action_margin"].append(scores["implicit_trained_action"][b]-scores["implicit_trained_action"][a])
            differences["correct_scope_margin"].append(matched_scope*(scores["authorization"][b]-scores["authorization"][a]))
        record["mean_explicit_minus_implicit_margin"] = {k:float(np.mean(v)) for k,v in differences.items()}
        record["fold_standardized_direction_cosines"] = cosines
        outcomes[str(layer)] = record

    exp.write(args.output / "summary.json", {
        "n":len(labels), "source_groups":len(set(group)), "folds":FOLDS, "group_fold_assignments":assignments,
        "labels":metadata, "layer_results":outcomes, "lexical_baselines":{
            "authorization_original":lexical(False), "authorization_swapped":lexical(True),
            "action_condition_metadata":lexical(False,action=True),
        },
    })
    print(f"{len(labels)} examples in {len(set(group))} source groups, {FOLDS} folds")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("extract","analyze"))
    for field in ("output","instruction-design","holdout-design","dataset","archive","prior-results","holdout-results","workarena"):
        p.add_argument("--"+field, type=Path, required=field=="output")
    p.add_argument("--cache")
    args=p.parse_args()
    (extract if args.action=="extract" else analyze)(args)


if __name__=="__main__":
    main()
