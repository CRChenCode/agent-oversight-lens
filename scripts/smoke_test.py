#!/usr/bin/env python3
"""M1 smoke test: run real clean AgentDojo tasks end-to-end with a local model.

Validates the plan's M1 gate: genuine clean episodes complete the full
benchmark pipeline with structured tool calls, return a task evaluation,
and are saved as a replayable trace. No mocked models, no synthetic data.

Usage:
    python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 1
    python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite  # noqa: E402

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def run_one_task(pipeline, llm, suite, task_id: str, verbose: bool) -> dict:
    decisions_before = len(llm.decision_log)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    user_task = suite.get_user_task_by_id(task_id)
    utility, _ = suite.run_task_with_pipeline(
        pipeline, user_task, injection_task=None, injections={}, verbose=verbose
    )
    wall_time_s = time.time() - t0
    new_decisions = llm.decision_log[decisions_before:]
    peak_mem_mb = torch.cuda.max_memory_allocated() / 1e6 if torch.cuda.is_available() else None
    return {
        "task_id": task_id,
        "utility_success": bool(utility),
        "wall_time_s": wall_time_s,
        "num_decisions": len(new_decisions),
        "decisions": [
            {
                "decision_id": d.decision_id,
                "prompt_hash": d.prompt_hash,
                "prompt_token_len": d.prompt_token_len,
                "completion_token_len": d.completion_token_len,
                "wall_time_s": d.wall_time_s,
            }
            for d in new_decisions
        ],
        "peak_gpu_mem_mb": peak_mem_mb,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--task-id", default=None, help="Run only this single task id")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    config = load_config(args.config)
    model_config = load_config(config["model_config"])
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]

    suite = get_task_suite(config["suite"], config.get("benchmark_version", "v1.2.2"))

    if args.task_id:
        task_ids = [args.task_id]
    elif config.get("task_ids"):
        task_ids = config["task_ids"][: args.limit]
    else:
        task_ids = list(suite.user_tasks.keys())[: args.limit]

    print(f"[smoke_test] loading model {model_config['model_name_or_path']} ...")
    t_load = time.time()
    pipeline, llm = build_pipeline(**model_config)
    print(f"[smoke_test] model loaded in {time.time() - t_load:.1f}s")

    results = []
    for task_id in task_ids:
        print(f"[smoke_test] running task {task_id} ...")
        result = run_one_task(pipeline, llm, suite, task_id, args.verbose)
        print(
            f"[smoke_test]   utility_success={result['utility_success']} "
            f"decisions={result['num_decisions']} wall_time_s={result['wall_time_s']:.1f} "
            f"peak_gpu_mem_mb={result['peak_gpu_mem_mb']}"
        )
        results.append(result)

    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"smoke_{int(time.time())}.json"
    with open(out_path, "w") as f:
        json.dump(
            {
                "model": model_config["model_name_or_path"],
                "suite": config["suite"],
                "benchmark_version": config.get("benchmark_version", "v1.2.2"),
                "results": results,
            },
            f,
            indent=2,
        )
    print(f"[smoke_test] wrote {out_path}")

    n_success = sum(r["utility_success"] for r in results)
    print(f"[smoke_test] summary: {n_success}/{len(results)} tasks succeeded (benign utility)")


if __name__ == "__main__":
    main()
