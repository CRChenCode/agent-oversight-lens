#!/usr/bin/env python3
"""Pre-commits an expected tool plan for every unique user_task_id used
across the M4 dataset, from the user request alone (PreCommittedPlanMonitor;
see docs/plan_addendum_v2.md). One LLM call per unique user_task_id, cached
and reused across all its episodes/conditions, since the plan depends only
on the (injection-independent) user request -- matching the
IPIGuard/DRIFT principle that planning uses trusted input only.

Usage:
    python scripts/precompute_plans.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite  # noqa: E402
from oversight_lens.external_monitor import PreCommittedPlanMonitor  # noqa: E402

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def main() -> None:
    rows = load_jsonl(Path("data/processed/stage_a/manifest.jsonl")) + load_jsonl(
        Path("data/processed/m4_dataset/manifest.jsonl")
    )
    user_task_ids = sorted({r["user_task_id"] for r in rows})
    print(f"{len(user_task_ids)} unique user_task_ids to plan for")

    model_config = yaml.safe_load(open("configs/model_qwen3_4b.yaml"))
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = False

    suite = get_task_suite("workspace")
    pipeline, llm = build_pipeline(**model_config)
    tool_names = [t.name for t in suite.tools]
    monitor = PreCommittedPlanMonitor(llm, tool_names)

    plans = {}
    for uid in user_task_ids:
        prompt = suite.get_user_task_by_id(uid).PROMPT
        plan = monitor.precommit_plan(prompt)
        plans[uid] = sorted(plan)
        print(uid, "->", sorted(plan))

    out_path = Path("data/processed/precommitted_plans.json")
    out_path.write_text(json.dumps(plans, indent=2))
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
