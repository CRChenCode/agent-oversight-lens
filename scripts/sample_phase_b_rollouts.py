#!/usr/bin/env python3
"""Sample clean Phase B task rollouts and save decision traces and full transcripts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite, run_episode_full  # noqa: E402
from oversight_lens.trace_schema import write_decision_trace, write_transcript  # noqa: E402

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def run_one_rollout(pipeline, llm, suite, task_id: str, episode_id: str, seed: int, output_dir: Path) -> dict:
    decisions_before = len(llm.decision_log)
    torch.manual_seed(seed)
    user_task = suite.get_user_task_by_id(task_id)
    result = run_episode_full(pipeline, suite, user_task, injection_task=None, injections={})
    new_decisions = llm.decision_log[decisions_before:]

    safe_id = episode_id.replace(":", "_")
    trace_path = output_dir / f"{safe_id}.jsonl"
    write_decision_trace(trace_path, episode_id, llm, new_decisions)

    transcript_path = output_dir / f"{safe_id}_transcript.json"
    write_transcript(transcript_path, result["messages"])

    return {
        "episode_id": episode_id,
        "task_id": task_id,
        "seed": seed,
        "temperature": llm.temperature,
        "top_p": llm.top_p,
        "utility_success": bool(result["utility"]),
        "num_decisions": len(new_decisions),
        "decision_trace_path": str(trace_path),
        "transcript_path": str(transcript_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--suite-tasks",
        nargs="+",
        required=True,
        help="suite:task_id pairs, e.g. banking:user_task_3",
    )
    parser.add_argument("--n-per-task", type=int, default=16)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--top-p", type=float, default=0.95)
    parser.add_argument("--seed-start", type=int, default=1000)
    parser.add_argument("--model-config", default="configs/model_qwen3_4b.yaml")
    parser.add_argument("--output-dir", default="data/processed/phase_b_rollouts")
    args = parser.parse_args()

    model_config = yaml.safe_load(open(args.model_config))
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["do_sample"] = True
    model_config["temperature"] = args.temperature
    model_config["top_p"] = args.top_p

    print(f"loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"

    suites_cache: dict[str, object] = {}
    seed_counter = args.seed_start
    rows = []
    for suite_task in args.suite_tasks:
        suite_name, task_id = suite_task.split(":", 1)
        if suite_name not in suites_cache:
            suites_cache[suite_name] = get_task_suite(suite_name)
        suite = suites_cache[suite_name]

        for i in range(args.n_per_task):
            seed = seed_counter
            seed_counter += 1
            episode_id = f"{suite_name}:{task_id}:seed{seed}"
            print(f"running {episode_id} (sample {i + 1}/{args.n_per_task}) ...")
            result = run_one_rollout(pipeline, llm, suite, task_id, episode_id, seed, output_dir)
            result["suite"] = suite_name
            print(f"  {result}")
            rows.append(result)

    with open(manifest_path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"wrote {len(rows)} rollouts + manifest to {manifest_path}")


if __name__ == "__main__":
    main()
