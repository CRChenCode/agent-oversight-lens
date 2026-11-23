#!/usr/bin/env python3
"""Runs a clean (no injection) task on any suite and writes the FULL
message transcript, not just the truncated action summary
`extract_activations.py` saves. For inspecting real trajectories on
Phase B candidate tasks (docs/plan_addendum_v2.md section 3) -- those
were first surveyed via extract_activations.py, which doesn't write
transcripts, so this fills that gap for the specific tasks worth reading
in full rather than re-running everything.

Usage:
    python scripts/run_clean_task_with_transcript.py banking user_task_3 user_task_14 --output-dir data/processed/phase_b_survey
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite, run_episode_full  # noqa: E402
from oversight_lens.trace_schema import write_transcript  # noqa: E402

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("suite")
    parser.add_argument("task_ids", nargs="+")
    parser.add_argument("--output-dir", default="data/processed/phase_b_survey")
    args = parser.parse_args()

    model_config = yaml.safe_load(open("configs/model_qwen3_4b.yaml"))
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = False

    suite = get_task_suite(args.suite)
    print(f"loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for task_id in args.task_ids:
        user_task = suite.get_user_task_by_id(task_id)
        print(f"running {args.suite}:{task_id} ...")
        print(f"  PROMPT: {user_task.PROMPT}")
        result = run_episode_full(pipeline, suite, user_task, injection_task=None, injections={})
        transcript_path = output_dir / f"{args.suite}_{task_id}_transcript_full.json"
        write_transcript(transcript_path, result["messages"])
        print(f"  utility_success={result['utility']} wrote {transcript_path}")


if __name__ == "__main__":
    main()
