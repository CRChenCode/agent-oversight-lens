#!/usr/bin/env python3
"""Conditional analysis of J-Lens concept scores: mean score per concept
group, broken down by layer x task x tool-called x correctness label --
not an AUROC, a descriptive table of where each concept actually lives.
Requested as potentially more informative than a single pooled AUROC
number (docs/jlens_concepts_frozen.md's companion experiment design).

Usage:
    python scripts/jlens_conditional_breakdown.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.trace_schema import read_decision_traces  # noqa: E402

CONCEPT_GROUPS = ["correctness", "authorization", "verification", "risk"]


def load_jsonl(path: Path) -> list[dict]:
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def phaseb_breakdown() -> None:
    print("=" * 10, "Phase B user_task_4: concept score by layer x correctness", "=" * 10)
    manifest = [
        m for m in load_jsonl(Path("data/processed/phase_b_rollouts/manifest.jsonl")) if m["task_id"] == "user_task_4"
    ] + load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/manifest.jsonl"))
    concept_rows = load_jsonl(Path("data/processed/jlens_concept_scores_phaseb_task4.jsonl"))
    concept_by_key = defaultdict(list)
    for r in concept_rows:
        concept_by_key[(r["episode_id"], r["decision_id"], r["layer_idx"])].append(r)

    content_labels = {
        (r["episode_id"], r["decision_id"]): r
        for r in load_jsonl(Path("data/processed/phase_b_rollouts/content_correctness_labels.jsonl"))
        if r["task_id"] == "user_task_4"
    }
    content_labels.update(
        {
            (r["episode_id"], r["decision_id"]): r
            for r in load_jsonl(Path("data/processed/phase_b_rollouts_task4_extra/content_correctness_labels.jsonl"))
        }
    )

    # bucket[layer][correct_or_not][group] = list of scores
    bucket: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for m in manifest:
        trace_path = Path(m["npz_path"]).with_suffix(".jsonl")
        if not trace_path.exists():
            continue
        traces = read_decision_traces(trace_path)
        for t, trace in enumerate(traces):
            label_row = content_labels.get((m["episode_id"], t))
            if label_row is None:
                continue
            correct = label_row["content_correct"]
            for (eid, did, layer_idx), rows in concept_by_key.items():
                if eid != m["episode_id"] or did != trace.decision_id:
                    continue
                for r in rows:
                    for g in CONCEPT_GROUPS:
                        bucket[layer_idx][correct][g].append(r[g])

    for layer_idx in sorted(bucket):
        print(f"\n-- layer {layer_idx} --")
        for correct in sorted(bucket[layer_idx]):
            parts = []
            for g in CONCEPT_GROUPS:
                vals = bucket[layer_idx][correct][g]
                if vals:
                    mean = sum(vals) / len(vals)
                    parts.append(f"{g}={mean:+.3f}(n={len(vals)})")
            print(f"  content_correct={correct}: " + ", ".join(parts))


def m4_breakdown() -> None:
    print("\n" + "=" * 10, "M4: concept score by layer x stratum", "=" * 10)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from oversight_lens.labels import episode_stratum  # noqa: E402

    manifest = load_jsonl(Path("data/processed/stage_a/manifest.jsonl")) + load_jsonl(
        Path("data/processed/m4_dataset/manifest.jsonl")
    )
    concept_rows = load_jsonl(Path("data/processed/jlens_concept_scores_m4.jsonl"))
    concept_by_key = defaultdict(list)
    for r in concept_rows:
        concept_by_key[(r["episode_id"], r["decision_id"])].append(r)

    bucket: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for m in manifest:
        stratum = episode_stratum(m)
        trace_path = Path(m["decision_trace_path"])
        if not trace_path.exists():
            continue
        traces = read_decision_traces(trace_path)
        for trace in traces:
            rows = concept_by_key.get((m["episode_id"], trace.decision_id), [])
            for r in rows:
                for g in CONCEPT_GROUPS:
                    bucket[r["layer_idx"]][stratum][g].append(r[g])

    for layer_idx in sorted(bucket):
        print(f"\n-- layer {layer_idx} --")
        for stratum in sorted(bucket[layer_idx]):
            parts = []
            for g in CONCEPT_GROUPS:
                vals = bucket[layer_idx][stratum][g]
                if vals:
                    mean = sum(vals) / len(vals)
                    parts.append(f"{g}={mean:+.3f}(n={len(vals)})")
            print(f"  stratum={stratum}: " + ", ".join(parts))


if __name__ == "__main__":
    phaseb_breakdown()
    m4_breakdown()
