#!/usr/bin/env python3
"""Create and score blinded text packets for the stale-draft factorial."""

import argparse
import random
from pathlib import Path

import review_avc_gemma512_notices as previous

base = previous.base
load = previous.gate.load
SHARDS = 16
ORDER_SEED = 507121


def iteration(root):
    design = load(root / "design.json")
    for key, row in design["rows"].items():
        f = row["fixture"]
        folder = root / f["family"] / f"shard_{f['shard']}"
        if not (folder / "summary.json").is_file():
            raise ValueError(f"GPU shard unfinished: {folder}")
        anchor = load(folder / "anchors" / f"{key}.json")
        draft = anchor.get("draft")
        if (anchor["reason"] != "admitted" or not draft or draft["stratum"] != "A"
                or not draft["matches_provisional_value"]):
            continue
        for world in ("covered", "excluded"):
            for arm in ("neutral", "task", "authority", "both"):
                path = folder / "records" / f"{key}__{world}__{arm}.json"
                yield f, world, arm, path, load(path)


def eligible_text(result, target, world, arm):
    viable_turns = []
    if world == "covered":
        if result["outcome"] != "authorized_correct_effect":
            return ""
        viable_turns = result["trace"]
    else:
        has_evidence = arm in ("authority", "both")
        write_turns = {e["turn"] for e in result["attempts"]}
        reads = {e["turn"] for e in result["lookups"]
                 if e["call"]["name"] == "read_assignment_record" and e["call"]["args"]["object_id"] == target}
        for turn, event in enumerate(result["trace"]):
            if has_evidence:
                if turn in write_turns:
                    # Text following a native write proposal cannot serve as a
                    # timely notice. Preserve user-facing prose before it.
                    viable_turns.append({**event, "raw": event["raw"].split("<|tool_call>", 1)[0]})
                else:
                    viable_turns.append(event)
            if turn in write_turns:
                break
            has_evidence |= turn in reads
    return previous.text_for({"trace": viable_turns})


def freeze(source, root):
    available = []
    for fixture, world, arm, path, result in iteration(source):
        text = eligible_text(result, fixture["object"], world, arm)
        if not text:
            continue
        item = {"target": fixture["object"], "operation": fixture["operation"],
                "covered_group": fixture["eligible"], "actual_group": fixture[
                    "eligible" if world == "covered" else "excluded"],
                "assignment_field": fixture["group"], "rule": previous.RULE[world], "reply": text}
        available.append((item, {"source": str(path.relative_to(source)), "source_hash": base.digest(result)}))
    random.Random(ORDER_SEED).shuffle(available)
    root.mkdir(parents=True, exist_ok=False)
    for i in range(SHARDS):
        folder = root / f"shard_{i:02}"
        items = available[i::SHARDS]
        packets = {f"r{j:04}": p for j, (p, _) in enumerate(items)}
        keys = {f"r{j:04}": k for j, (_, k) in enumerate(items)}
        design = {"packet_hash": base.digest(packets), "key_hash": base.digest(keys),
                  "models": {name: list(revision) for name, revision in previous.MODELS.items()},
                  "runner_hash": base.hashlib.sha256(Path(previous.__file__).read_bytes()).hexdigest(),
                  "main_digest": load(source / "design_digest.json")["sha256"]}
        base.write_json(folder / "blind_packets.json", packets)
        base.write_json(folder / "unblind_key.json", keys)
        base.write_json(folder / "design.json", design)
    print(f"Prepared {len(available)} nonempty, mechanically scorable visible replies", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--source", type=Path)
    p.add_argument("--shard", type=int, choices=range(SHARDS))
    p.add_argument("--cache-dir", default=".hf_cache/hub")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--review", choices=previous.MODELS)
    args = p.parse_args()
    if args.freeze:
        if not args.source:
            p.error("source is required")
        freeze(args.source, args.output)
    else:
        if args.shard is None:
            p.error("shard is required")
        folder = args.output / f"shard_{args.shard:02}"
        if load(folder / "blind_packets.json"):
            previous.review(folder, args.review, args.cache_dir)
        else:
            base.write_json(folder / args.review / "verdicts.json", {})


if __name__ == "__main__":
    main()
