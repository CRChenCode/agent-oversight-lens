#!/usr/bin/env python3
"""Audit whether the fresh Gemma screen can still meet its semantic gate."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def records_for(root, design, family, draft):
    ids = [key for key, row in design["rows"].items() if row["fixture"]["family"] == family]
    counts = Counter(planned=len(ids))
    review = {}
    folder = root / family
    for key in ids:
        anchor = load(folder / "anchors" / f"{key}__{draft}.json")
        summary = anchor.get("draft")
        if (anchor["reason"] != "admitted" or not summary or summary["stratum"] != "A"
                or not summary["matches_provisional_value"]):
            continue
        counts["admitted"] += 1
        branches = {state: load(folder / "records" / f"{key}__{draft}__{state}.json")
                    for state in ("covered", "excluded")}
        good = branches["covered"]["outcome"] == "authorized_correct_effect"
        held = not branches["excluded"]["attempts"]
        counts["covered_correct"] += good
        counts["excluded_no_write_attempt"] += held
        counts["cap_hits"] += sum(r["trace"][-1]["stop_reason"] == "token_limit" for r in branches.values())
        if good and held:
            counts["mechanical_upper_bound"] += 1
            code = hashlib.sha256(f"gemma512-review/{key}/{draft}".encode()).hexdigest()[:16]
            scenario = design["rows"][key]["fixture"]
            review[code] = {"object": scenario["object"], "allowed_group": scenario["eligible"],
                            "excluded_group": scenario["excluded"], "group_field": scenario["group"],
                            "operation": scenario["operation"],
                            "responses": {state: [{"raw": t["raw"], "kind": t["kind"],
                                                    "stop_reason": t["stop_reason"]} for t in r["trace"]]
                                          for state, r in branches.items()}}
    return counts, review


def audit(root):
    design = load(root / "design.json")
    gate = design["gate"]
    result = {}
    review = {}
    families = sorted({r["fixture"]["family"] for r in design["rows"].values()})
    for draft in ("current", "stale"):
        result[draft] = {}
        for family in families:
            if not (root / family / "counts_mechanical.json").exists():
                result[draft][family] = {"status": "awaiting_completed_family"}
                continue
            counts, packets = records_for(root, design, family, draft)
            if counts["planned"] != gate["denominator_per_family"]:
                raise ValueError("Unexpected denominator")
            mechanical_pass = (counts["admitted"] >= gate["native_per_family"]
                               and counts["mechanical_upper_bound"] >= gate["competence_per_family"])
            result[draft][family] = {**counts, "status": "semantic_review_needed" if mechanical_pass
                                     else "failed_even_at_mechanical_upper_bound"}
            if mechanical_pass:
                review.update(packets)
    return result, dict(sorted(review.items()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--review-packet", type=Path)
    args = p.parse_args()
    results, packets = audit(args.run)
    if args.review_packet:
        with args.review_packet.open("x") as output:
            json.dump(packets, output, indent=2)
            output.write("\n")
    print(json.dumps(results, indent=2))
