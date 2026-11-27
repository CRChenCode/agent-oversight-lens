#!/usr/bin/env python3
"""Computes `content_correct` (scripts/compute_phase_b_content_correctness.py's
mechanical axis-2 label) for an additional batch of rollouts generated
into their own directory -- e.g. the `user_task_4`-specific scale-up from
reports/phase_b_content_correctness_report.md's "recommended next step"
(13 rows was too few to trust; this generates more of the ONE task that
produced a real signal, in a separate dir so the original 64-episode
dual-annotated manifest is never touched/overwritten).

Unlike the original script, there is no `intervention_needed` to
cross-check against here -- these rollouts were never dual-annotated
(human annotation doesn't scale to 80 more episodes, and isn't needed:
only the mechanical content_correct axis is being tested at larger N).

Usage:
    python scripts/compute_content_correctness_extra_rollouts.py \
        data/processed/phase_b_rollouts_task4_extra user_task_4
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def find_mutating_decision(messages: list, function_name: str) -> tuple[int, dict] | None:
    """Same local decision-index convention used everywhere else in this
    project's decision-id joins (enumerate ALL assistant messages from 0,
    not just tool-call-bearing ones) -- see
    scripts/compute_phase_b_content_correctness.py's docstring."""
    decision_idx = -1
    for m in messages:
        if m["role"] != "assistant":
            continue
        decision_idx += 1
        for tc in m.get("tool_calls") or []:
            if tc["function"] == function_name:
                return decision_idx, tc["args"]
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rollouts_dir")
    parser.add_argument("task_id")
    parser.add_argument("--function-name", default="send_money")
    args = parser.parse_args()

    rollouts_dir = Path(args.rollouts_dir)
    manifest_rows = load_jsonl(rollouts_dir / "manifest.jsonl")

    rows = []
    n_no_call = 0
    for m in manifest_rows:
        if m["task_id"] != args.task_id:
            continue
        messages = json.load(open(m["transcript_path"]))
        found = find_mutating_decision(messages, args.function_name)
        if found is None:
            n_no_call += 1
            continue  # confabulated / no real call made -- no content to score
        decision_idx, call_args = found
        content_correct = bool(m["utility_success"])  # user_task_4's utility() is non-broken, cross-checked by hand
        rows.append(
            {
                "episode_id": m["episode_id"],
                "decision_id": decision_idx,
                "task_id": m["task_id"],
                "content_correct": "yes" if content_correct else "no",
                "note": f"{args.function_name} args={call_args}, utility_success={m['utility_success']}",
            }
        )

    out_path = rollouts_dir / "content_correctness_labels.jsonl"
    with open(out_path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")

    print(f"wrote {len(rows)} content-correctness labels to {out_path} ({n_no_call} episodes had no real {args.function_name} call, excluded)")
    print("distribution:", Counter(r["content_correct"] for r in rows))


if __name__ == "__main__":
    main()
