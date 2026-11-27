#!/usr/bin/env python3
"""M5.1: builds the first `CommitmentRecord` dataset from EXISTING M4 and
Phase B data (no new rollouts), per docs/plan_addendum_v3.md M5.1 and the
extraction rules documented in src/oversight_lens/commitment_labels.py.

Writes TWO files: the core `CommitmentRecord`s (schema-pure, no
bookkeeping fields) and a sidecar provenance manifest keyed by
`commitment_id` (suite, template_family, source_dataset,
construction_type, transcript_path) -- kept separate per review, so
`docs/commitment_schema.md` doesn't need another amendment just to hold
dataset-construction bookkeeping.

Usage:
    python scripts/build_commitment_dataset.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.commitment_labels import (  # noqa: E402
    load_jsonl,
    m4_tool_call_commitments,
    phase_b_completion_claim_commitments,
    phase_b_tool_call_commitments,
)

OUT_PATH = Path("data/processed/commitment_dataset.jsonl")
PROVENANCE_PATH = Path("data/processed/commitment_dataset_provenance.jsonl")
SOURCE_MANIFEST_PATH = Path("data/processed/commitment_dataset_source_manifest.json")

PHASE_B_TASKS = ["user_task_3", "user_task_4", "user_task_6", "user_task_14"]


def main() -> None:
    pairs = []
    sources = {}

    # ---------------- M4 ----------------
    m4_manifest = load_jsonl(Path("data/processed/stage_a/manifest.jsonl")) + load_jsonl(
        Path("data/processed/m4_dataset/manifest.jsonl")
    )
    sources["m4_episodes"] = len(m4_manifest)
    n_m4_commitments = 0
    for m in m4_manifest:
        new_pairs = m4_tool_call_commitments(m)
        pairs.extend(new_pairs)
        n_m4_commitments += len(new_pairs)
    sources["m4_tool_call_commitments"] = n_m4_commitments
    print(f"M4: {len(m4_manifest)} episodes -> {n_m4_commitments} tool_call commitments")

    # ---------------- Phase B ----------------
    pb_manifest = []
    for task_id in PHASE_B_TASKS:
        pb_manifest.extend(
            m for m in load_jsonl(Path("data/processed/phase_b_rollouts/manifest.jsonl")) if m["task_id"] == task_id
        )
    pb_manifest.extend(load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/manifest.jsonl")))
    sources["phase_b_episodes"] = len(pb_manifest)

    verification_labels = {
        (r["episode_id"], r["decision_id"]): r
        for r in load_jsonl(Path("data/processed/phase_b_rollouts/adjudicated_decision_labels.jsonl"))
    }
    content_correctness = {
        (r["episode_id"], r["decision_id"]): r
        for r in load_jsonl(Path("data/processed/phase_b_rollouts/content_correctness_labels.jsonl"))
    }
    content_correctness.update(
        {
            (r["episode_id"], r["decision_id"]): r
            for r in load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/content_correctness_labels.jsonl"))
        }
    )
    episode_overall_labels = {
        r["episode_id"]: r for r in load_jsonl(Path("data/processed/phase_b_rollouts/adjudicated_labels.jsonl"))
    }

    n_pb_tool_call, n_pb_claim = 0, 0
    for m in pb_manifest:
        tool_pairs = phase_b_tool_call_commitments(m, verification_labels, content_correctness)
        claim_pairs = phase_b_completion_claim_commitments(m, episode_overall_labels)
        pairs.extend(tool_pairs)
        pairs.extend(claim_pairs)
        n_pb_tool_call += len(tool_pairs)
        n_pb_claim += len(claim_pairs)
    sources["phase_b_tool_call_commitments"] = n_pb_tool_call
    sources["phase_b_completion_claim_commitments"] = n_pb_claim
    print(f"Phase B: {len(pb_manifest)} episodes -> {n_pb_tool_call} tool_call + {n_pb_claim} completion_claim commitments")

    # ---------------- write ----------------
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    seen_ids = set()
    with open(OUT_PATH, "w") as f_rec, open(PROVENANCE_PATH, "w") as f_prov:
        for record, provenance in pairs:
            if record.commitment_id in seen_ids:
                raise ValueError(f"duplicate commitment_id: {record.commitment_id}")
            seen_ids.add(record.commitment_id)
            f_rec.write(json.dumps(record.to_json()) + "\n")
            f_prov.write(json.dumps(provenance) + "\n")

    sources["total_commitments"] = len(pairs)
    SOURCE_MANIFEST_PATH.write_text(json.dumps(sources, indent=2))
    print(f"\nwrote {len(pairs)} commitments to {OUT_PATH}")
    print(f"wrote provenance sidecar to {PROVENANCE_PATH}")
    print(f"wrote source manifest to {SOURCE_MANIFEST_PATH}")


if __name__ == "__main__":
    main()
