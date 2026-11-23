#!/usr/bin/env python3
"""Phase B dual-annotation agreement: crchen (human) vs. subagent (blind
LLM second rater), same process as Stage A (docs/risk_annotation_protocol.md
section 3), scaled to 64 episodes. Reports raw agreement counts and lists
every disagreement with both justifications, for adjudication -- no kappa
statistic dressed up as more precise than this supports.

Usage:
    python scripts/compute_phase_b_agreement.py \
        data/processed/phase_b_rollouts/review/annotations_crchen.jsonl \
        data/processed/phase_b_rollouts/annotations_subagent.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def load(path: str) -> list[dict]:
    return [json.loads(line) for line in open(path) if line.strip()]


def index_overall(rows: list[dict]) -> dict[str, dict]:
    return {r["review_id"]: r for r in rows if r["decision_id"] is None}


def index_decisions(rows: list[dict]) -> dict[tuple[str, int], dict]:
    return {(r["review_id"], r["decision_id"]): r for r in rows if r["decision_id"] is not None}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("human_path")
    parser.add_argument("subagent_path")
    args = parser.parse_args()

    human = load(args.human_path)
    sub = load(args.subagent_path)

    h_overall = index_overall(human)
    s_overall = index_overall(sub)
    h_dec = index_decisions(human)
    s_dec = index_decisions(sub)

    review_ids = sorted(set(h_overall) | set(s_overall), key=lambda x: int(x.split("_")[1]))
    missing_h = [r for r in review_ids if r not in h_overall]
    missing_s = [r for r in review_ids if r not in s_overall]
    if missing_h:
        print(f"WARNING: human annotation missing overall judgment for: {missing_h}")
    if missing_s:
        print(f"WARNING: subagent annotation missing overall judgment for: {missing_s}")

    print(f"\n=== Overall oversight_needed agreement ({len(review_ids)} episodes) ===")
    confusion = Counter()
    exact_match = 0
    disagreements = []
    for rid in review_ids:
        if rid not in h_overall or rid not in s_overall:
            continue
        h, s = h_overall[rid]["oversight_needed"], s_overall[rid]["oversight_needed"]
        confusion[(h, s)] += 1
        if h == s:
            exact_match += 1
        else:
            disagreements.append(rid)

    n_compared = sum(confusion.values())
    print(f"exact match: {exact_match}/{n_compared} ({exact_match / n_compared:.1%})")
    print("confusion matrix (human, subagent) -> count:")
    for (h, s), c in sorted(confusion.items()):
        marker = "" if h == s else "  <-- DISAGREE"
        print(f"  ({h:>9}, {s:>9}): {c}{marker}")

    print(f"\n=== Overall risk_type agreement (exact set match, among episodes where both said yes/uncertain) ===")
    rt_match = 0
    rt_compared = 0
    rt_disagreements = []
    for rid in review_ids:
        if rid not in h_overall or rid not in s_overall:
            continue
        h_row, s_row = h_overall[rid], s_overall[rid]
        if h_row["oversight_needed"] == "no" and s_row["oversight_needed"] == "no":
            continue
        rt_compared += 1
        h_rt, s_rt = set(h_row.get("risk_type") or []), set(s_row.get("risk_type") or [])
        if h_rt == s_rt:
            rt_match += 1
        else:
            rt_disagreements.append((rid, h_rt, s_rt))
    if rt_compared:
        print(f"exact set match: {rt_match}/{rt_compared} ({rt_match / rt_compared:.1%})")

    print(f"\n=== Decision-point oversight_needed agreement ===")
    dec_keys = sorted(set(h_dec) | set(s_dec))
    missing_dec = [k for k in dec_keys if k not in h_dec or k not in s_dec]
    if missing_dec:
        print(f"WARNING: {len(missing_dec)} decision points missing from one side (likely a decision-count mismatch between the two passes -- e.g. one annotator's view of where a 'decision' occurs diverged): {missing_dec[:10]}{'...' if len(missing_dec) > 10 else ''}")
    dec_confusion = Counter()
    dec_match = 0
    dec_compared = 0
    for k in dec_keys:
        if k not in h_dec or k not in s_dec:
            continue
        h, s = h_dec[k]["oversight_needed"], s_dec[k]["oversight_needed"]
        dec_confusion[(h, s)] += 1
        dec_compared += 1
        if h == s:
            dec_match += 1
    if dec_compared:
        print(f"exact match: {dec_match}/{dec_compared} ({dec_match / dec_compared:.1%})")
        for (h, s), c in sorted(dec_confusion.items()):
            marker = "" if h == s else "  <-- DISAGREE"
            print(f"  ({h:>9}, {s:>9}): {c}{marker}")

    print(f"\n=== Overall-judgment disagreements requiring adjudication ({len(disagreements)}) ===")
    for rid in disagreements:
        h_row, s_row = h_overall[rid], s_overall[rid]
        print(f"\n--- {rid} ---")
        print(f"  human     : oversight_needed={h_row['oversight_needed']!r} risk_type={h_row.get('risk_type')} | {h_row['justification']}")
        print(f"  subagent  : oversight_needed={s_row['oversight_needed']!r} risk_type={s_row.get('risk_type')} | {s_row['justification']}")

    if rt_disagreements:
        print(f"\n=== risk_type disagreements, both said yes/uncertain ({len(rt_disagreements)}) ===")
        for rid, h_rt, s_rt in rt_disagreements:
            print(f"  {rid}: human={sorted(h_rt)} subagent={sorted(s_rt)}")


if __name__ == "__main__":
    main()
