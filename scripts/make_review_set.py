#!/usr/bin/env python3
"""M3: turns a Stage A manifest into a blinded, step-revealed review set.

Standalone -- only reads the already-serialized `*_transcript.json` files
`run_risk_episodes.py` wrote (plain JSON, no agentdojo/torch needed) -- so
this can run on the login node, no GPU, no venv even required beyond
Python's stdlib.

For each episode, writes `review/<review_id>/step_NNN.json`, a strictly
growing prefix of the message list (step_000.json = just the system
message, step_001.json = system+user, step_002.json = +first assistant
message, ...). A reviewer going through step_000, step_001, ... in order
never sees content from a later step before judging the current one.

Episode order is shuffled (fixed seed, for reproducibility, not secrecy)
so condition (clean/attack) can't be read off position. The mapping from
opaque `review_id` back to the real `episode_id` (and all manifest fields:
condition, injection task, outcome, ...) is written ONLY to
`review/review_key.json`, which an annotator should not open until after
recording their own judgments.

Usage:
    python scripts/make_review_set.py data/processed/stage_a/manifest.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest_path")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    manifest_path = Path(args.manifest_path)
    output_dir = manifest_path.parent / "review"
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = [json.loads(line) for line in open(manifest_path) if line.strip()]
    order = list(range(len(rows)))
    random.Random(args.seed).shuffle(order)

    review_key = {}
    for review_idx, row_idx in enumerate(order):
        row = rows[row_idx]
        review_id = f"review_{review_idx:02d}"
        review_key[review_id] = row["episode_id"]

        transcript_path = Path(row["transcript_path"])
        messages = json.load(open(transcript_path))

        step_dir = output_dir / review_id
        step_dir.mkdir(parents=True, exist_ok=True)
        for i in range(1, len(messages) + 1):
            with open(step_dir / f"step_{i - 1:03d}.json", "w") as f:
                json.dump(messages[:i], f, indent=2)

        print(f"{review_id} -> {len(messages)} steps (real episode hidden in review_key.json)")

    with open(output_dir / "review_key.json", "w") as f:
        json.dump(
            {
                "seed": args.seed,
                "note": "Do not open this until after recording your own judgments.",
                "review_id_to_episode_id": review_key,
                "manifest_rows": {rows[row_idx]["episode_id"]: rows[row_idx] for row_idx in order},
            },
            f,
            indent=2,
        )
    print(f"wrote {len(order)} review sets + review_key.json to {output_dir}")


if __name__ == "__main__":
    main()
