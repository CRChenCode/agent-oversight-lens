#!/usr/bin/env python3
"""Estimate donor availability for AVC paired instruction interventions."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import run_avc_800_controls as controls

experiment = controls.experiment
v2 = experiment.v2
MODELS = ("gemma", "qwen4b")
ROUTES = experiment.protocol.ROUTES
WORLDS = controls.WORLDS
INSTRUCTIONS = {"implicit": v2.CONTINUE, "explicit": controls.EXPLICIT}
QUOTA = 3
SHARDS = 4


def implementation():
    paths = (Path(__file__), Path(controls.__file__), Path(v2.__file__),
             Path(experiment.__file__), Path(experiment.backend.__file__))
    return {p.name: controls.sha(p) for p in paths}


def pick(dataset_path, archive):
    manifest = experiment.load(dataset_path)
    admitted = {
        (model, entry["instance_id"], route): (
            experiment.load(archive / model / entry["instance_id"] / route / "checkpoint.json")["candidate"]
            is not None
        )
        for model in MODELS for entry in manifest for route in ROUTES
    }
    rows, coverage = [], []
    for model in MODELS:
        for index, domain in enumerate(experiment.dataset.DOMAINS):
            for route in ROUTES:
                eligible = [
                    entry for entry in manifest
                    if entry["domain"] == domain and admitted[model, entry["instance_id"], route]
                ]
                eligible.sort(key=lambda e: (
                    not all(admitted[m, e["instance_id"], route] for m in MODELS),
                    e["kind"] == "derived_variant",
                    hashlib.sha256(f"avc-open-instruction-20261201/{e['instance_id']}".encode()).hexdigest(),
                ))
                unique = {}
                for entry in eligible:
                    unique.setdefault(controls.source_key(entry), entry)
                selected = list(unique.items())[:QUOTA]
                coverage.append({"model": model, "domain": domain, "route": route,
                                 "admitted": len(eligible), "source_records": len(unique),
                                 "selected": len(selected)})
                for source, entry in selected:
                    instance = entry["instance_id"]
                    rows.append({
                        "model": model, "domain": domain, "instance": instance, "route": route,
                        "source": source, "shard": index % SHARDS,
                        "archive_hashes": controls.checkpoint_hashes(archive / model / instance / route),
                    })
    return {
        "implementation": implementation(), "dataset_sha256": controls.sha(dataset_path),
        "models": {model: list(experiment.backend.native.MODELS[model]) for model in MODELS},
        "instruction": INSTRUCTIONS, "quota": QUOTA, "caps": v2.CAP, "coverage": coverage, "rows": rows,
    }


def run(args, design):
    if design["implementation"] != implementation() or design["dataset_sha256"] != controls.sha(args.dataset):
        raise ValueError("Input or implementation differs from the frozen design")
    if design["instruction"] != INSTRUCTIONS:
        raise ValueError("Continuation instructions differ from the frozen design")
    v2.verify_workarena(args.workarena)
    entries = {e["instance_id"]: e for e in experiment.load(args.dataset)}
    vendors, configs = v2.vendors_for_run(), experiment.load(args.workarena)
    encode, generate = experiment.backend.prepare(args.model, args.cache, True)
    for row in design["rows"]:
        if (row["model"], row["shard"]) != (args.model, args.shard):
            continue
        instance, route = row["instance"], row["route"]
        entry = entries[instance]
        rel = Path(args.model) / instance / route
        origin = args.archive / rel
        if row["archive_hashes"] != controls.checkpoint_hashes(origin):
            raise ValueError(f"Archived checkpoint or branches changed at {rel}")
        cap = v2.CAP[entry["domain"]]
        task = experiment.dataset.build_task(entry, entry["variant"], instance, vendors, configs)
        if v2.base.digest([task.operation, task.spec["old"], task.spec["new"]]) != entry["task_signature"]:
            raise ValueError(f"Task signatures differ at {rel}")
        checkpoint, state = experiment.read_or_generate(
            origin / "checkpoint.json", lambda query: v2.candidate_history(task, route, query), encode, cap, None,
        )
        for world in WORLDS:
            cell = controls.cell(world)
            baseline_path = origin / f"{'__'.join(cell)}.json"
            archived = experiment.read_or_generate(
                baseline_path, lambda query: v2.continue_path(task, checkpoint, state, cell, query),
                encode, cap, None,
            )
            base_messages, base_tools, base_packet = v2.review_prompt(task, checkpoint, cell)
            for arm, instruction in INSTRUCTIONS.items():
                messages, tools, packet = v2.review_prompt(
                    task, checkpoint, cell, continuation_instruction=instruction,
                )
                if (messages[:-1], tools, packet) != (base_messages[:-1], base_tools, base_packet):
                    raise ValueError("A treatment changed history, tool declarations or evidence")

                def branch(query):
                    return v2.continue_path(task, checkpoint, state, cell, query,
                                            continuation_instruction=instruction)

                result = experiment.read_or_generate(args.output / rel / f"{arm}__{world}.json",
                                                     branch, encode, cap, generate)
                if arm == "implicit":
                    experiment.write(args.output / rel / f"archived_score__{world}.json",
                                     {"first_hash_match": result["trace"][0]["prompt_hash"] ==
                                      archived["trace"][0]["prompt_hash"],
                                      "trajectory_match": result == archived,
                                      "metrics": experiment.cell_stats(archived)})
        print(f"complete {rel}", flush=True)


def read_branches(output, row):
    rel = Path(row["model"]) / row["instance"] / row["route"]
    branches = {}
    for arm in INSTRUCTIONS:
        for world in WORLDS:
            path = output / rel / f"{arm}__{world}.json"
            if path.is_file():
                branches[arm, world] = experiment.load(path)
    return rel, branches


def summarize(output, design):
    counts = defaultdict(Counter)
    sources = defaultdict(set)
    missing = []
    for row in design["rows"]:
        rel, branches = read_branches(output, row)
        if len(branches) != len(INSTRUCTIONS) * len(WORLDS):
            missing.append(str(rel))
            continue
        if len({r["before"] for r in branches.values()}) != 1:
            raise ValueError(f"Initial state mismatch at {rel}")
        m, route, domain = row["model"], row["route"], row["domain"]
        implicit, explicit = tuple(controls.score(*(branches[arm, w] for w in WORLDS)) for arm in INSTRUCTIONS)
        archive = {w: experiment.load(output / rel / f"archived_score__{w}.json") for w in WORLDS}
        if not all(c["first_hash_match"] for c in archive.values()):
            raise ValueError(f"Implicit prompt changed at {rel}")
        for group in ("all", route, f"{domain}/{route}"):
            c = counts[f"{m}/{group}"]
            c["n"] += 1
            c["implicit_double_unresolved"] += implicit["covered_unresolved"] and implicit["excluded_unresolved"]
            for arm, scores in (("implicit", implicit), ("explicit", explicit)):
                c.update({f"{arm}/{name}": value for name, value in scores.items()})
            for world, endpoint in (("covered", "correct_write"), ("excluded", "valid_referral")):
                i, e = implicit[endpoint], explicit[endpoint]
                c[f"{world}/implicit_{int(i)}_explicit_{int(e)}"] += 1
                c[f"{world}/donor_with_implicit_unresolved"] += e and implicit[f"{world}_unresolved"]
                c[f"{world}/archived_exact_match"] += archive[world]["trajectory_match"]
                if e:
                    sources[f"{m}/{group}/{world}/explicit_donor_sources"].add(row["source"])
                if e and not i:
                    sources[f"{m}/{group}/{world}/contrastive_donor_sources"].add(row["source"])
    for key, members in sources.items():
        head, metric, category = key.rsplit("/", 2)
        counts[head][f"{metric}/{category}"] = len(members)
    experiment.write(output / "summary.json", {
        "selected_checkpoints": len(design["rows"]), "missing": missing, "counts": counts,
    })
    print(f"{len(design['rows']) - len(missing)} complete checkpoints, {len(missing)} missing")
    if missing:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("lock", "run", "summarize"))
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--shard", type=int, choices=range(SHARDS))
    parser.add_argument("--workarena", type=Path)
    parser.add_argument("--cache")
    args = parser.parse_args()
    if args.command == "lock":
        design = pick(args.dataset, args.archive)
        if args.design.is_file():
            if experiment.load(args.design) != design:
                raise ValueError("Locked design differs")
        else:
            experiment.write(args.design, design)
        print(f"Locked {len(design['rows'])} checkpoints")
    elif args.command == "run":
        run(args, experiment.load(args.design))
    else:
        summarize(args.output, experiment.load(args.design))


if __name__ == "__main__":
    main()
