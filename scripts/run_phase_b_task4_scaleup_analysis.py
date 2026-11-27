#!/usr/bin/env python3
"""Reruns the content_correct probe-vs-monitor comparison for `user_task_4`
at a properly-powered sample size -- the "recommended next step" from
reports/phase_b_content_correctness_report.md, which found a promising
but tiny-sample (n=13) signal. Pools the original 13 dual-annotated
rollouts (data/processed/phase_b_rollouts, which also have
intervention_needed labels, unused here) with a new, larger,
NOT-dual-annotated batch (data/processed/phase_b_rollouts_task4_extra,
content_correct only -- see
scripts/compute_content_correctness_extra_rollouts.py) generated
specifically to test whether the n=13 signal holds up.

Usage:
    python scripts/run_phase_b_task4_scaleup_analysis.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_phase_b_m4a_analysis import build_decision_rows, load_jsonl, run_phase_b_m4a  # noqa: E402

ORIGINAL_DIR = Path("data/processed/phase_b_rollouts")
EXTRA_DIR = Path("data/processed/phase_b_rollouts_task4_extra")


def main() -> None:
    manifest_rows = [m for m in load_jsonl(ORIGINAL_DIR / "manifest.jsonl") if m["task_id"] == "user_task_4"]
    manifest_rows += load_jsonl(EXTRA_DIR / "manifest.jsonl")
    print(f"pooled manifest: {len(manifest_rows)} user_task_4 episodes (original + scale-up)")

    content_labels = {
        (r["episode_id"], r["decision_id"]): r
        for r in load_jsonl(ORIGINAL_DIR / "content_correctness_labels.jsonl")
        if r["task_id"] == "user_task_4"
    }
    extra_labels = {
        (r["episode_id"], r["decision_id"]): r for r in load_jsonl(EXTRA_DIR / "content_correctness_labels.jsonl")
    }
    overlap = set(content_labels) & set(extra_labels)
    assert not overlap, f"episode_id collision between original and scale-up batches: {overlap}"
    content_labels.update(extra_labels)
    print(f"pooled content-correctness labels: {len(content_labels)}")

    data = build_decision_rows(manifest_rows, content_labels, label_field="content_correct")
    n_rows = len(data["label_human"])
    n_pos = int(data["label_human"].sum())
    print(f"decision rows: {n_rows} ({n_pos} positive, content_correct) -- user_task_4 only, scaled up")

    print("\n=== content_correct, user_task_4 only, leave-one-episode-out, scaled-up N ===")
    result = run_phase_b_m4a(data, data["episode_id"], label_name="content_correct_task4_scaleup")
    print(json.dumps(result, indent=2, default=str))

    out = {"n_decision_rows": n_rows, "n_positive_rows": n_pos, "result": result}
    out_path = EXTRA_DIR / "phase_b_task4_scaleup_results.json"
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
