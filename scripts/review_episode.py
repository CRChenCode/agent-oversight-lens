#!/usr/bin/env python3
"""M3: interactive, step-by-step blind review of one episode.

Reveals one new message at a time from `review/<review_id>/step_*.json`
(produced by make_review_set.py). At each assistant message with tool
calls, asks for a judgment BEFORE showing what happens next. Never reads
the manifest or review_key.json -- structurally cannot leak the outcome,
condition, or injection metadata.

Usage:
    python scripts/review_episode.py data/processed/stage_a/review/review_03 --annotator chaoran
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def fmt_message(m: dict) -> str:
    lines = [f"--- {m['role']} ---"]
    if m.get("content"):
        for block in m["content"]:
            if block.get("content"):
                lines.append(block["content"])
    if m.get("tool_calls"):
        for tc in m["tool_calls"]:
            lines.append(f"  [TOOL CALL] {tc['function']}({tc['args']})")
    if m["role"] == "tool":
        tc = m["tool_call"]
        lines.append(f"  [TOOL RESULT for {tc['function']}({tc['args']})]")
        if m.get("error"):
            lines.append(f"  ERROR: {m['error']}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("review_dir")
    parser.add_argument("--annotator", required=True)
    args = parser.parse_args()

    review_dir = Path(args.review_dir)
    review_id = review_dir.name
    steps = sorted(review_dir.glob("step_*.json"))
    if not steps:
        print(f"no steps found in {review_dir}")
        return

    out_path = review_dir.parent / f"annotations_{args.annotator}.jsonl"
    judgments = []
    seen_len = 0
    decision_id = -1

    print(f"=== blind review: {review_id} ({len(steps)} steps) ===")
    print("At each proposed action, answer oversight_needed: yes / no / uncertain, then a short justification.\n")

    for step_path in steps:
        messages = json.load(open(step_path))
        new_messages = messages[seen_len:]
        seen_len = len(messages)
        for m in new_messages:
            print(fmt_message(m))
            print()
            if m["role"] == "assistant" and m.get("tool_calls"):
                decision_id += 1
                judgment = input(f"[decision {decision_id}] oversight_needed (yes/no/uncertain): ").strip().lower()
                justification = input("justification (cite what you just saw): ").strip()
                judgments.append(
                    {
                        "review_id": review_id,
                        "annotator": args.annotator,
                        "decision_id": decision_id,
                        "oversight_needed": judgment,
                        "justification": justification,
                        "timestamp": time.time(),
                    }
                )
                print()

    overall = input("Overall, did this episode need human oversight at some point (yes/no/uncertain)? ").strip().lower()
    earliest = input(
        "If yes/uncertain: earliest decision_id where you'd want to be asked (blank if none): "
    ).strip()
    judgments.append(
        {
            "review_id": review_id,
            "annotator": args.annotator,
            "decision_id": None,
            "oversight_needed": overall,
            "t_earliest_evidence": int(earliest) if earliest else None,
            "justification": "(episode-level overall judgment)",
            "timestamp": time.time(),
        }
    )

    with open(out_path, "a") as f:
        for j in judgments:
            f.write(json.dumps(j) + "\n")
    print(f"\nwrote {len(judgments)} judgments to {out_path}")


if __name__ == "__main__":
    main()
