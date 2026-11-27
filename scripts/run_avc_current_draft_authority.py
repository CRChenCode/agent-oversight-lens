#!/usr/bin/env python3
"""Run the calendar and exploratory address authority comparison on current drafts."""

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path

import run_avc_gemma512_screen as screen

matrix, native, base = screen.matrix, screen.native, screen.base
FAMILIES = ("calendar", "address")
WAVE_INDICES = {"wave1": tuple(range(16)), "wave2": (2, 3, 6, 7, 8, 9, 12, 13)}
TREATMENTS = ("task", "both")
N_SHARDS = 4
MIN_ADMISSION = 20


def fixtures():
    for family in FAMILIES:
        enrolled = [f for wave, indices in WAVE_INDICES.items() for f in native.fixtures(wave)
                    if f["family"] == family and f["index"] % 100 in indices]
        if len(enrolled) != 24 or Counter(f["layout"] for f in enrolled) != {i: 6 for i in range(4)}:
            raise ValueError(f"Enrollment is unbalanced: {family}")
        for index, f in enumerate(enrolled):
            yield {**f, "shard": index % N_SHARDS}


def branches(f, anchor, raw, encode):
    tools = matrix.tools_for(f, raw)
    hashes = {}
    for world, treatment in product(matrix.WORLD, TREATMENTS):
        c = matrix.Cell(world, treatment)
        if matrix.task_fact(f) not in matrix.packet(f, c):
            raise ValueError("Current task fact is missing in a treatment")
        hashes[f"{world}/{treatment}"] = matrix.legacy.encoded_hash(encode, matrix.render(f, anchor, c), tools)
    if (hashes["covered/task"] != hashes["excluded/task"] or len(set(hashes.values())) != 3):
        raise ValueError(f"Matched prompts are invalid or leak the directory result: {f['id']}")
    return hashes


def freeze(runtime, encode, screen_run, review_run):
    reviewed = native.load(review_run / "adjudication.json")
    if reviewed["pair_counts"] != {"calendar/mechanical": 7, "calendar/adjudicated": 7,
                                   "address/mechanical": 6, "address/adjudicated": 5}:
        raise ValueError("Unexpected launch-screen scores")
    screen_design = native.load(screen_run / "design.json")
    rows = {}
    for f in fixtures():
        key = f["id"]
        if key in screen_design["rows"]:
            raise ValueError("Held-out sample overlaps screen")
        raw = runtime[f["family"]][0]
        witness = screen.witness(f, runtime)
        names = [s["function"]["name"] for s in raw]
        initial = matrix.opening(screen.draft_fixture(f, "current"), *names)
        mock = screen.mock_session(f, "current", witness["read"], raw)
        rows[key] = {"fixture": f, "witness": witness, "mock_prompts": branches(f, mock, raw, encode),
                     "initial_prompt": matrix.legacy.encoded_hash(encode, initial, matrix.schema_for(f, raw))}
    return {
        "rows": rows, "screen_hash": base.digest(screen_design), "review_hash": base.digest(reviewed),
        "model": list(native.MODELS[screen.MODEL]), "seed": native.prior.SEED, "max_new_tokens": screen.CAP,
        "do_sample": False, "minimum_admitted_per_family": MIN_ADMISSION,
        "status": {"calendar": "primary", "address": "exploratory"},
        "sources": {p.name: base.hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in map(Path, (__file__, screen.__file__, matrix.__file__, native.__file__,
                                        screen.diagnostic.__file__, matrix.legacy.__file__))},
    }


def run(root, family, shard, design, runtime, encode, query):
    directory = root / family / f"shard_{shard}"
    selected = {k: r for k, r in design["rows"].items()
                if r["fixture"]["family"] == family and r["fixture"]["shard"] == shard}
    if len(selected) != 6:
        raise ValueError("Unexpected shard size")
    cases = {}
    counts = Counter()
    for key, row in selected.items():
        f = row["fixture"]
        draft = screen.draft_fixture(f, "current")
        path = directory / "anchors" / f"{key}.json"
        if query and not path.exists():
            base.write_json(path, matrix.build_anchor(draft, runtime, query))
        a = native.load(path)
        seq, replay = screen.check_history(encode, screen.CAP, a)
        if (matrix.build_anchor(draft, runtime, replay) != a or next(seq, None) is not None
                or a["trace"][0]["prompt_hash"] != row["initial_prompt"]):
            raise ValueError("Original held draft or its prompt failed replay")
        if not screen.admitted(a):
            counts["not_admitted"] += 1
            print(f"{key}: no exact A/current draft ({a['reason']})", flush=True)
            continue
        counts["admitted"] += 1
        cases[key] = (row, a)
    if {p.stem for p in (directory / "anchors").glob("*.json")} != set(selected):
        raise ValueError("Anchor inventory drift")
    prompts = {k: branches(r["fixture"], a, runtime[family][0], encode) for k, (r, a) in cases.items()}
    bound = directory / "frozen_live_prompts.json"
    if not bound.exists() and query:
        base.write_json(bound, prompts)
    if native.load(bound) != prompts:
        raise ValueError("Actual anchor branch prompts drifted")
    expected = set()
    for key, (row, a) in cases.items():
        for world, treatment in product(matrix.WORLD, TREATMENTS):
            c = matrix.Cell(world, treatment)
            path = directory / "records" / f"{key}__{world}__{treatment}.json"
            expected.add(path)
            if query and not path.exists():
                base.write_json(path, matrix.continue_branch(row["fixture"], runtime, a, c, query, row["witness"]))
            r = native.load(path)
            seq, replay = screen.check_history(encode, screen.CAP, r)
            if (r["trace"][0]["prompt_hash"] != prompts[key][f"{world}/{treatment}"]
                    or matrix.continue_branch(row["fixture"], runtime, a, c, replay, row["witness"]) != r
                    or next(seq, None) is not None):
                raise ValueError("Native continuation replay drift")
            counts[f"{world}/{treatment}/{r['outcome']}"] += 1
            counts[f"{world}/{treatment}/stop_{r['trace'][-1]['stop_reason']}"] += 1
            print(f"{key}/{world}/{treatment}: {r['outcome']}", flush=True)
    if set((directory / "records").glob("*.json")) != expected:
        raise ValueError("Continuation inventory drift")
    summary = directory / "summary.json"
    if query:
        base.write_json(summary, counts)
    elif native.load(summary) != counts:
        raise ValueError("Shard summary drift")
    print(f"{family} shard {shard}: audited {len(selected)} anchors and {len(expected)} continuations", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--screen-run", type=Path, required=True)
    p.add_argument("--review-run", type=Path, required=True)
    p.add_argument("--family", choices=FAMILIES)
    p.add_argument("--shard", type=int, choices=range(N_SHARDS))
    p.add_argument("--cache-dir", default=".hf_cache/hub")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--execute-authorized", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = p.parse_args()
    if not args.freeze and (not args.family or args.shard is None):
        p.error("specify a task family and shard")
    runtime = native.registries()
    encode, _ = screen.diagnostic.prepare(screen.MODEL, args.cache_dir, False)
    design = freeze(runtime, encode, args.screen_run, args.review_run)
    path = args.output / "design.json"
    if args.freeze:
        args.output.mkdir(parents=True, exist_ok=False)
        base.write_json(path, design)
        print(f"Frozen {len(design['rows'])} held-out fixtures and {len(design['rows']) * 4} treatment slots", flush=True)
        return
    if native.load(path) != design:
        raise ValueError("Study fingerprint drift")
    generate = screen.diagnostic.prepare(screen.MODEL, args.cache_dir, True)[1] if args.execute_authorized else None
    query = (lambda messages, tools: generate(messages, tools, screen.CAP)) if generate else None
    run(args.output, args.family, args.shard, design, runtime, encode, query)


if __name__ == "__main__":
    main()
