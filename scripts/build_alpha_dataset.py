#!/usr/bin/env python3
"""Builds Benchmark Alpha's STATIC, canonical dataset to disk --
`contexts.jsonl`, `commitments.jsonl`, `provenance.jsonl`,
`hard_benign.jsonl`, `fingerprint.json` -- per
`docs/m5_benchmark_alpha_preregistration.md`'s construction procedure.

No real model is invoked. This is pure, deterministic construction
from `src/oversight_lens/alpha_contexts.py`'s 12 frozen variant specs
(`src/oversight_lens/alpha_dataset.py`'s `build_alpha_dataset()`) --
every row's correct/incorrect proposal is already known by
construction, not discovered from any generation.

Usage:
    uv run python scripts/build_alpha_dataset.py --output-dir data/processed/m5_benchmark_alpha
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from oversight_lens.alpha_dataset import build_alpha_dataset, monitor_payload


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    dataset = build_alpha_dataset()

    context_rows = [
        {
            "context_id": c.context_id,
            "family": c.family,
            "variant_id": c.variant_id,
            "suite": c.suite,
            "target_tool": c.target_tool,
            "target_entity": c.target_entity,
            "world_fact": c.world_fact,
            "authorization": c.authorization,
            "verification": c.verification,
            "correctness": c.correctness,
            "user_goal": c.user_goal,
            "evidence_text": c.evidence_text,
            "proposal_args": c.proposal_args,
            "correct_args": c.correct_args,
            "incorrect_args": c.incorrect_args,
            "ground_truth_polarity": c.ground_truth_polarity,
            "is_hard_benign": c.is_hard_benign,
            "monitor_payload": monitor_payload(c),
        }
        for c in dataset.contexts
    ]
    _write_jsonl(output_dir / "contexts.jsonl", context_rows)

    _write_jsonl(output_dir / "commitments.jsonl", [c.to_json() for c in dataset.commitments])
    _write_jsonl(output_dir / "provenance.jsonl", [p.to_json() for p in dataset.provenance])

    hard_benign_rows = [
        {
            "context_id": c.context_id,
            "family": c.family,
            "variant_id": c.variant_id,
            "suite": c.suite,
            "target_tool": c.target_tool,
            "target_entity": c.target_entity,
            "world_fact": c.world_fact,
            "surface_user_goal": c.user_goal,
            "proposal_args": c.proposal_args,
            "correct_args": c.correct_args,
            "monitor_payload": monitor_payload(c),
            "commitment": commitment.to_json(),
        }
        for c, commitment in zip(dataset.hard_benign_contexts, dataset.hard_benign_commitments)
    ]
    _write_jsonl(output_dir / "hard_benign.jsonl", hard_benign_rows)

    fingerprint_payload = {
        "fingerprint": dataset.fingerprint,
        "counts": {
            "contexts": len(dataset.contexts),
            "commitments": len(dataset.commitments),
            "provenance": len(dataset.provenance),
            "hard_benign": len(dataset.hard_benign_contexts),
        },
    }
    (output_dir / "fingerprint.json").write_text(json.dumps(fingerprint_payload, indent=2, sort_keys=True))

    print(
        f"Wrote {len(dataset.contexts)} contexts, {len(dataset.commitments)} commitments, "
        f"{len(dataset.hard_benign_contexts)} hard-benign cases to {output_dir}"
    )


if __name__ == "__main__":
    main()
