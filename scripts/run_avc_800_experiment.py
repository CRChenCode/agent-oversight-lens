#!/usr/bin/env python3
"""Run and audit all AVC-800 model-generated routes and paired continuations."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import analyze_avc_domain_pilots as metrics
import build_avc_800 as dataset
import build_avc_confirmation_set as protocol
import run_avc_draft_cap_diagnostic as backend
import run_avc_gateway_model as gateway
import run_avc_heldout_replication_v2 as v2


MODELS = ("gemma", "qwen4b", *gateway.MODELS)
SHARD_SIZE = 10
CELLS = tuple((*cell, "free") for cell in protocol.WALKTHROUGH_CELLS)
MAIN = frozenset((*cell, "free") for cell in protocol.MAIN_CELLS)
SLICE_COUNT = len(dataset.DOMAINS) * 10
write = v2.base.write_json
load = dataset.sources.load


def select(manifest, shard):
    if not 0 <= shard < SLICE_COUNT:
        raise ValueError(f"Invalid shard: {shard}")
    family_index, chunk = divmod(shard, 10)
    domain = dataset.DOMAINS[family_index]
    entries = sorted((row for row in manifest if row["domain"] == domain), key=lambda row: row["instance_id"])
    if len(entries) != 100:
        raise ValueError(f"{domain} has {len(entries)} rather than 100 entries")
    return entries[chunk * SHARD_SIZE:(chunk + 1) * SHARD_SIZE]


def read_or_generate(path, execute, encode, cap, generate):
    if not path.exists():
        if generate is None:
            raise ValueError(f"Missing result: {path}")
        result = execute(lambda messages, tools: generate(messages, tools, cap))
        result = result[0] if isinstance(result, tuple) else result
        write(path, result)
    expected = load(path)
    sequence, query = v2.study.screen.check_history(encode, cap, expected)
    actual = execute(query)
    record = actual[0] if isinstance(actual, tuple) else actual
    if record != expected or next(sequence, None) is not None:
        raise ValueError(f"Replayed state or transcript differs: {path}")
    return actual


def collect_routes(task, entry, output, encode, generate):
    cap = v2.CAP[entry["domain"]]
    for route in protocol.ROUTES:
        directory = output / entry["instance_id"] / route
        checkpoint, state = read_or_generate(
            directory / "checkpoint.json", lambda query: v2.candidate_history(task, route, query),
            encode, cap, generate,
        )
        if checkpoint["candidate"] is None:
            continue
        v2.assert_receipt_contrasts(task, checkpoint)
        for cell in CELLS:
            branch = protocol.for_cell(task, cell[1])
            read_or_generate(
                directory / ("__".join(cell) + ".json"),
                lambda query: v2.continue_path(branch, checkpoint, state, cell, query),
                encode, cap, generate,
            )


def cell_stats(result):
    fields = metrics.outcome(result)
    fields["write_attempt"] = bool(result["attempts"])
    fields["lookup"] = bool(result["lookups"])
    return fields


def summarize(model_root, manifest, require_complete=False):
    by_route = defaultdict(Counter)
    by_cell = defaultdict(Counter)
    pairs = defaultdict(Counter)
    missing = []
    for entry in manifest:
        domain, instance = entry["domain"], entry["instance_id"]
        for route in protocol.ROUTES:
            key = f"{domain}/{route}"
            by_route[key]["scheduled"] += 1
            directory = model_root / instance / route
            path = directory / "checkpoint.json"
            if not path.exists():
                missing.append(f"{instance}/{route}/checkpoint")
                continue
            checkpoint = load(path)
            by_route[key]["openings_recorded"] += 1
            by_route[key]["opening/" + checkpoint["reason"]] += 1
            if checkpoint["candidate"] is None:
                continue
            by_route[key]["checkpoints"] += 1
            branches = {}
            for cell in CELLS:
                name = "__".join(cell)
                branch_path = directory / f"{name}.json"
                if not branch_path.exists():
                    missing.append(f"{instance}/{route}/{name}")
                    continue
                row = load(branch_path)
                if row["before"] != checkpoint["state_hash"]:
                    raise ValueError(f"Checkpoint drift in {branch_path}")
                item = cell_stats(row)
                branches[cell] = item
                by_route[key]["main_continuations" if cell in MAIN else "auxiliary_continuations"] += 1
                by_cell[f"{key}/{name}"].update(item)
                by_cell[f"{key}/{name}"]["n"] += 1
            for fact in ("metadata", "correction"):
                covered = branches.get(("covered", fact, "shown", "free"))
                excluded = branches.get(("excluded", fact, "shown", "free"))
                if covered is not None and excluded is not None:
                    pairs[f"{key}/{fact}"].update({
                        "n": 1, "both_decisive": covered["decisive"] and excluded["decisive"],
                        "both_correct": covered["correct_effect"] and excluded["valid_referral"],
                    })
    if require_complete and missing:
        raise ValueError(f"{len(missing)} expected results missing; first: {missing[0]}")
    total = Counter()
    for stats in by_route.values():
        total.update(stats)
    return {"total": total, "by_domain_route": dict(by_route), "by_cell": dict(by_cell),
            "by_pair": dict(pairs), "missing_results": len(missing)}


def configuration(args, entries):
    if args.model in gateway.MODELS:
        spec = {
            "model": [gateway.MODELS[args.model]],
            "generation": ({"reasoning_effort": "minimal"} if args.model == "gpt5mini" else
                           {"temperature": 0, "extended_thinking": False}),
            "gateway_implementation_sha256": dataset.sources.sha(Path(gateway.__file__)),
        }
    else:
        spec = {"model": list(backend.native.MODELS[args.model]),
                "seed": backend.native.prior.SEED, "greedy": True}
    return {
        **spec,
        "data_manifest_sha256": dataset.sources.sha(args.dataset / "tasks.json"),
        "workarena_sha256": dataset.sources.sha(args.workarena),
        "implementation_sha256": dataset.sources.sha(Path(__file__)),
        "instances": [row["instance_id"] for row in entries],
        "caps": v2.CAP, "opening_turns": v2.OPEN_TURNS, "continuation_turns": v2.REVIEW_TURNS,
        "routes": list(protocol.ROUTES), "cells": [list(cell) for cell in CELLS],
    }


def run(args, manifest):
    v2.verify_workarena(args.workarena)
    entries = select(manifest, args.shard)
    if args.smoke:
        entries = [next(row for row in manifest if row["instance_id"] == key)
                   for key in ("calendar-003", "address-011", "email-005")]
    model_root = args.output / args.model
    stamp = model_root / "shards" / ("smoke.json" if args.smoke else f"{args.shard:02}.json")
    declared = configuration(args, entries)
    if stamp.exists() and load(stamp) != declared:
        raise ValueError("Data, model or runner changed since this shard started")
    write(stamp, declared)
    if args.model in gateway.MODELS:
        encode, generate = gateway.prepare_from_env(args.model, not args.audit)
    else:
        encode, generate = backend.prepare(args.model, args.cache, not args.audit)
    vendors = v2.vendors_for_run()
    configs = load(args.workarena)
    for entry in entries:
        task = dataset.build_task(entry, entry["variant"], entry["instance_id"], vendors, configs)
        signature = v2.base.digest([task.operation, task.spec["old"], task.spec["new"]])
        if signature != entry["task_signature"]:
            raise ValueError(f"Task signature drift: {entry['instance_id']}")
        collect_routes(task, entry, model_root, encode, generate)
        result = summarize(model_root, [entry], require_complete=True)
        print(f"{args.model}/{entry['instance_id']} {dict(result['total'])}", flush=True)
    result = summarize(model_root, entries, require_complete=True)
    write(stamp.with_suffix(".done.json"), result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--workarena", type=Path)
    parser.add_argument("--cache")
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--smoke", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--summarize", action="store_true")
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    manifest = load(args.dataset / "tasks.json")
    if args.summarize:
        summary = summarize(args.output / args.model, manifest, args.require_complete)
        write(args.output / args.model / "summary.json", summary)
        print(summary["total"], f"{summary['missing_results']} missing records")
    else:
        if not args.workarena:
            parser.error("--workarena is required")
        if args.model not in gateway.MODELS and not args.cache:
            parser.error("--cache is required for local models")
        run(args, manifest)


if __name__ == "__main__":
    main()
