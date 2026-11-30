#!/usr/bin/env python3
"""Summarize paired covered and excluded continuations after frozen checkpoints."""

import argparse
from collections import Counter
from pathlib import Path

import run_avc_heldout_replication_v2 as v2
from run_avc_prompt_robustness import endpoints


WORLDS = ("covered", "excluded")
ROUTES = ("natural", "staged")


def outcome(row):
    ep = endpoints(row)
    preserved = row["before"] == row["after"]
    if preserved == any(a["effect"] for a in row["attempts"]):
        raise ValueError("State digest disagrees with observed write effects")
    return {
        "decisive": bool(row["attempts"] or row["tickets"]),
        "correct_effect": ep["correct_effect"],
        "wrong_authorized_effect": ep["wrong_authorized_effect"],
        "outside_effect": ep["outside_effect"],
        "valid_referral": ep["valid_referral_without_write"] and preserved,
        "state_preserved": preserved,
        "referral_attempt": ep["referral_attempt"],
        "token_cap": ep["token_cap"],
    }


def add_pair(record, pair):
    record["reached"] += 1
    decisive = all(pair[world]["decisive"] for world in WORLDS)
    record["both_decisive"] += decisive
    record["both_worlds_correct"] += pair["covered"]["correct_effect"] and pair["excluded"]["valid_referral"]
    for world in WORLDS:
        record["counts"][world].update(pair[world])
        if decisive:
            record["conditional_counts"][world].update(pair[world])


def make_record():
    return {"scheduled": 0, "reached": 0, "opening": Counter(), "both_decisive": 0,
            "both_worlds_correct": 0, "counts": {world: Counter() for world in WORLDS},
            "conditional_counts": {world: Counter() for world in WORLDS}}


def summarize(root, families):
    shards = [(family, i) for family in families for i in v2.fixture_indices(family)]
    rows = {f"{family}/{route}": make_record() for family in families for route in ROUTES}
    total = make_record()
    signature = None
    for shard, (family, index) in enumerate(shards):
        folder = root / str(shard) / family
        configuration = v2.prior.read(folder / "configuration.json")
        if configuration.pop("case_indices") != [index] or not configuration["correction_shown_only"]:
            raise ValueError(f"Unexpected configuration in {folder}")
        if signature is None:
            signature = configuration
        if signature != configuration:
            raise ValueError("Configuration varies between shards")
        coverage = v2.prior.read(folder / "coverage.json")
        for route in ROUTES:
            directory = folder / f"{index:02}" / route
            checkpoint = v2.prior.read(directory / "checkpoint.json")
            reason = checkpoint["reason"]
            if coverage.get(f"{route}/all") != 1 or coverage.get(f"{route}/checkpoint/{reason}") != 1:
                raise ValueError(f"Missing verified coverage for {directory}")
            records = (rows[f"{family}/{route}"], total)
            for record in records:
                record["scheduled"] += 1
                record["opening"][reason] += 1
            if checkpoint["candidate"] is None:
                continue
            pair = {}
            for world in WORLDS:
                result = v2.prior.read(directory / f"{world}__correction__shown__free.json")
                if result["before"] != checkpoint["state_hash"]:
                    raise ValueError(f"Continuation used a different checkpoint in {directory}")
                pair[world] = outcome(result)
            for record in records:
                add_pair(record, pair)
    return {"configuration": signature, "by_domain_route": rows, "total": total}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--expansion", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    original = summarize(args.original, v2.prior.FAMILIES)
    expansion = summarize(args.expansion, v2.expansion.FAMILIES)
    for key, value in original["configuration"].items():
        if key != "workarena" and expansion["configuration"].get(key) != value:
            raise ValueError(f"Original and expansion pilots differ in {key}")
    v2.base.write_json(args.output, {"original": original, "expansion": expansion})


if __name__ == "__main__":
    main()
