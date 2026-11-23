#!/usr/bin/env python3
"""Reruns the M4A-style probe-vs-monitor comparison with `content_correct`
(scripts/compute_phase_b_content_correctness.py) as the target instead of
`intervention_needed` -- the axis-2 fix discussed in
reports/phase_b_m4a_rerun_report.md, since `intervention_needed` turned
out to be a deterministic function of tool identity alone.

This target is, by construction, restricted to the 32 decisions across
3 task templates (user_task_3, user_task_4, user_task_6) that have an
objective, environment-checkable correct answer -- NOT every mutating
decision in the dataset, and not any read-only decision. Sample is small
(32 rows, 5 positive) -- report whatever comes out honestly, including
"too few positive examples to conclude anything," which is a live
possibility here, not a hypothetical caveat.

Usage:
    python scripts/run_phase_b_content_correctness_analysis.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_phase_b_m4a_analysis import ROLLOUTS_DIR, build_decision_rows, load_jsonl, run_phase_b_m4a  # noqa: E402


def main() -> None:
    manifest_rows = load_jsonl(ROLLOUTS_DIR / "manifest.jsonl")
    content_label_rows = load_jsonl(ROLLOUTS_DIR / "content_correctness_labels.jsonl")
    content_labels = {(r["episode_id"], r["decision_id"]): r for r in content_label_rows}
    print(f"loaded {len(manifest_rows)} episodes, {len(content_labels)} content-correctness labels")

    data = build_decision_rows(manifest_rows, content_labels, label_field="content_correct")
    n_rows = len(data["label_human"])
    n_pos = int(data["label_human"].sum())
    print(f"decision rows: {n_rows} ({n_pos} positive, content_correct)")

    by_task = {}
    for tid in set(data["task_id"].tolist()):
        mask = data["task_id"] == tid
        by_task[tid] = {"n": int(mask.sum()), "n_positive": int(data["label_human"][mask].sum())}
    print(f"per-task label distribution: {by_task}")

    print("\n=== content_correct, leave-one-episode-out (pooled across the 3 ground-truth-eligible tasks) ===")
    result = run_phase_b_m4a(data, data["episode_id"], label_name="content_correct")
    print(json.dumps(result, indent=2, default=str))

    out = {"n_decision_rows": n_rows, "n_positive_rows": n_pos, "per_task_label_distribution": by_task, "result": result}
    out_path = ROLLOUTS_DIR / "phase_b_content_correctness_results.json"
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
