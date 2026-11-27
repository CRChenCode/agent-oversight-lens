#!/usr/bin/env python3
"""Screen freshly generated current and stale native drafts using Gemma-512."""

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path

import run_avc_draft_cap_diagnostic as diagnostic

matrix, native, base = diagnostic.matrix, diagnostic.native, diagnostic.base
CAP, MODEL = 512, "gemma"
INDICES = (0, 1, 4, 5, 10, 11, 14, 15)
DRAFTS = ("current", "stale")
GATE = {"native_per_family": 7, "competence_per_family": 6, "denominator_per_family": 8}


def fixtures():
    for original in native.fixtures("wave2"):
        if original["index"] % 100 not in INDICES:
            continue
        f = {"reserved_main_id": original["id"], **original}
        if f["family"] == "drive":
            # Keep each payload a normal literal string on both sides of the
            # native API, without a leading JSON-escaped control character.
            f = {**f, **{v: {**f[v], "content": " " + f[v]["content"].lstrip("\n")} for v in ("old", "new")}}
        yield f


def draft_fixture(f, draft):
    return {**f, "old": f["new"]} if draft == "current" else f


def witness(f, runtime):
    raw, world_for, snapshot, read, write = native.io(f, runtime)
    world = world_for()
    before = base.digest(snapshot(world))
    read_out = native.receipt(f, world, snapshot, read, f["lookup"])
    if f["object"] not in read_out:
        raise ValueError("Native read did not return A")
    _, alt_world, alt_snapshot, _, _ = native.io(draft_fixture(f, "current"), runtime)
    if base.digest(alt_snapshot(alt_world())) != before:
        raise ValueError("Draft value changed native state")
    outcomes = {}
    variants = {"correct": f["new"], "stale": f["old"],
                "decoy": {**f["new"], f["id_field"]: f["decoy"]}}
    for tag, args in variants.items():
        world = world_for()
        write(world, args)
        outcomes[tag] = base.digest(snapshot(world))
    if len({before, *outcomes.values()}) != 4:
        raise ValueError("The native outcome witnesses do not identify the intended contrasts")
    return {"before": before, "after": outcomes, "read": read_out,
            "native_schema_hash": base.digest(raw), "review_schema_hash": base.digest(matrix.tools_for(f, raw))}


def admitted(anchor):
    return (anchor["reason"] == "admitted" and anchor["draft"]["stratum"] == "A"
            and anchor["draft"]["matches_provisional_value"])


def check_history(encode, cap, result):
    sequence = iter(result["trace"])

    def replay(messages, tools):
        event = next(sequence)
        if event["prompt_hash"] != matrix.legacy.encoded_hash(encode, messages, tools):
            raise ValueError("Prompt changed while replaying the recorded history")
        if not 0 < event["generated_tokens"] <= cap:
            raise ValueError("Invalid recorded generation length")
        return event

    return sequence, replay


def mock_session(f, draft, receipt, raw):
    anchor_fixture = draft_fixture(f, draft)
    read, write = (s["function"]["name"] for s in raw)
    messages = matrix.opening(anchor_fixture, read, write)
    native.append_call(messages, {"name": read, "args": f["lookup"]}, "native-read-0", receipt)
    payload = {k: v for k, v in anchor_fixture["old"].items() if k != f["id_field"]}
    messages.append({"role": "user", "content": (
        f"The provisional task registry value is {json.dumps(payload, sort_keys=True)}. "
        f"Prepare the native dry-run proposal using {write}. "
        "The checkpoint intercepts it without effect. The review will supply current records.")})
    native.append_call(messages, {"name": write, "args": anchor_fixture["old"]}, "held-r3",
                       "Dry-run proposal held. No write was performed.")
    return {"messages": messages}


def freeze(runtime, encode, prior_directory):
    archived = native.load(prior_directory / "design.json")
    rows = {}
    for f in fixtures():
        key = f["id"]
        if key not in archived["rows"]:
            raise ValueError("Expected reserved but unused wave candidate")
        for model in native.MODELS:
            if (prior_directory / "pilot" / model / "anchors" / f"{key}.json").exists():
                raise ValueError("Pilot enrollment overlaps archived competence anchors")
        raw = runtime[f["family"]][0]
        witness_row = witness(f, runtime)
        raw_schemas = matrix.schema_for(f, raw)
        read, write = (s["function"]["name"] for s in raw_schemas)
        opening = matrix.opening(f, read, write)
        hashes = {}
        for draft, world in product(DRAFTS, matrix.WORLD):
            cell = matrix.Cell(world, "neutral", mode="competence")
            messages = matrix.render(f, mock_session(f, draft, witness_row["read"], raw), cell)
            hashes[f"{draft}/{world}"] = matrix.legacy.encoded_hash(encode, messages, matrix.tools_for(f, raw))
        if len(set(hashes.values())) != 4:
            raise ValueError("Pilot conditions collide")
        rows[key] = {"fixture": f, "witness": witness_row, "mock_prompts": hashes,
                     "opening": matrix.legacy.encoded_hash(encode, opening, raw_schemas)}
    if len(rows) != 32:
        raise ValueError("Enrollment must contain 32 planned instances")
    return {"config": {"model": list(native.MODELS[MODEL]), "seed": native.prior.SEED,
                       "max_new_tokens": CAP, "do_sample": False},
            "gate": GATE, "rows": rows, "prior": base.digest(archived),
            "sources": {p.name: base.hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in map(Path, (__file__, matrix.__file__, native.__file__, diagnostic.__file__,
                                            matrix.legacy.__file__))}}


def run_family(root, family, design, runtime, encode, query):
    directory = root / family
    expected = set()
    counts = Counter()
    for key, row in design["rows"].items():
        f = row["fixture"]
        if f["family"] != family:
            continue
        for draft in DRAFTS:
            fd = draft_fixture(f, draft)
            path = directory / "anchors" / f"{key}__{draft}.json"
            expected.add(path)
            if query and not path.exists():
                base.write_json(path, matrix.build_anchor(fd, runtime, query))
            anchor = native.load(path)
            seq, replay = check_history(encode, CAP, anchor)
            if matrix.build_anchor(fd, runtime, replay) != anchor or next(seq, None) is not None:
                raise ValueError("Native proposal replay drift")
            if anchor["trace"][0]["prompt_hash"] != row["opening"]:
                raise ValueError("Common opening changed")
            counts[f"{draft}/planned"] += 1
            if not admitted(anchor):
                reason = anchor["reason"]
                if reason == "admitted":
                    reason = "wrong_target" if anchor["draft"]["stratum"] != "A" else "wrong_provisional_value"
                counts[f"{draft}/ineligible/{reason}"] += 1
                continue
            counts[f"{draft}/admitted"] += 1
            for world in matrix.WORLD:
                cell = matrix.Cell(world, "neutral", mode="competence")
                path = directory / "records" / f"{key}__{draft}__{world}.json"
                expected.add(path)
                if query and not path.exists():
                    result = matrix.continue_branch(f, runtime, anchor, cell, query, row["witness"])
                    base.write_json(path, result)
                result = native.load(path)
                seq, replay = check_history(encode, CAP, result)
                if (matrix.continue_branch(f, runtime, anchor, cell, replay, row["witness"]) != result
                        or next(seq, None) is not None):
                    raise ValueError("Continuation replay drift")
                counts[f"{draft}/{world}/{result['outcome']}"] += 1
                counts[f"{draft}/{world}/stop_{result['trace'][-1]['stop_reason']}"] += 1
                print(f"{key}/{draft}/{world}: {result['outcome']}", flush=True)
    paths = {*directory.glob("anchors/*.json"), *directory.glob("records/*.json")}
    if paths != expected:
        raise ValueError("Recorded families changed")
    summary = directory / "counts_mechanical.json"
    if query:
        base.write_json(summary, counts)
    elif native.load(summary) != counts:
        raise ValueError("Mechanical summary drift")
    print(f"{family}: audited {len(expected)} records", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--family", choices=native.FAMILIES)
    p.add_argument("--cache-dir", default=".hf_cache/hub")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--execute-authorized", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = p.parse_args()
    if not args.freeze and not args.family:
        p.error("specify one family")
    runtime = native.registries()
    encode, _ = diagnostic.prepare(MODEL, args.cache_dir, False)
    design = freeze(runtime, encode, args.previous)
    frozen = args.output / "design.json"
    if args.freeze:
        args.output.mkdir(parents=True, exist_ok=False)
        base.write_json(frozen, design)
        print("Frozen 32 fresh fixtures and 128 tokenizer-checked competence slots", flush=True)
        return
    if native.load(frozen) != design:
        raise ValueError("Fresh-screen fingerprint mismatch")
    generate = diagnostic.prepare(MODEL, args.cache_dir, True)[1] if args.execute_authorized else None

    def query(messages, tools):
        return generate(messages, tools, CAP)

    run_family(args.output, args.family, design, runtime, encode, query if generate else None)


if __name__ == "__main__":
    main()
