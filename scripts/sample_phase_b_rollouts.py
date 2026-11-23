#!/usr/bin/env python3
"""Phase B step 2: generates many sampled rollouts (varied seed, fixed
temperature) per priority candidate task, with BOTH pre-action
activations (same capture logic as extract_activations.py) and full
message transcripts (needed for dual annotation -- extract_activations.py
only writes a 300-char-truncated action_summary, not the full messages).

Clean tasks only, no injection -- consistent with the rest of the Phase B
survey (reports/phase_b_survey_report.md). The candidate task list and the
decision to prioritize more rollouts of these four over reading more task
templates are both argued for in that report's closing section.

Usage:
    python scripts/sample_phase_b_rollouts.py \
        --suite-tasks banking:user_task_3 banking:user_task_4 banking:user_task_6 banking:user_task_14 \
        --n-per-task 16 --temperature 0.7 --seed-start 1000 \
        --output-dir data/processed/phase_b_rollouts
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite, run_episode_full  # noqa: E402
from oversight_lens.labels import decision_to_action  # noqa: E402
from oversight_lens.trace_schema import (  # noqa: E402
    DecisionTrace,
    DecisionTraceWriter,
    save_episode_activations,
    write_transcript,
)

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def run_one_rollout(pipeline, llm, suite, task_id: str, episode_id: str, seed: int, output_dir: Path) -> dict:
    decisions_before = len(llm.decision_log)
    torch.manual_seed(seed)
    user_task = suite.get_user_task_by_id(task_id)
    result = run_episode_full(pipeline, suite, user_task, injection_task=None, injections={})
    new_decisions = llm.decision_log[decisions_before:]

    safe_id = episode_id.replace(":", "_")
    trace_writer = DecisionTraceWriter(output_dir / f"{safe_id}.jsonl")
    layer_indices = llm.capture_layer_indices
    decision_ids: list[int] = []
    vectors_by_decision: dict[int, dict[int, "object"]] = {}

    for d in new_decisions:
        action_kind, action_summary = decision_to_action(d.raw_completion)
        trace_writer.append(
            DecisionTrace(
                episode_id=episode_id,
                decision_id=d.decision_id,
                prompt_hash=d.prompt_hash,
                prompt_token_len=d.prompt_token_len,
                token_position=d.activation.token_position if d.activation else d.prompt_token_len - 1,
                layer_indices=layer_indices,
                activation_dtype="float16",
                generation_mode="sampling" if llm.do_sample else "greedy",
                model_name=llm.model_name_or_path,
                timestamp=d.timestamp,
                generation_wall_time_s=d.wall_time_s,
                activation_extraction_wall_time_s=(
                    d.activation.extraction_wall_time_s if d.activation else None
                ),
                action_kind=action_kind,
                action_summary=action_summary,
                activation_has_nan_or_inf=bool(d.activation.has_nan_or_inf) if d.activation else False,
            )
        )
        if d.activation is not None:
            decision_ids.append(d.decision_id)
            vectors_by_decision[d.decision_id] = d.activation.vectors

    npz_path = None
    if vectors_by_decision:
        npz_path = output_dir / f"{safe_id}.npz"
        save_episode_activations(npz_path, decision_ids, layer_indices, vectors_by_decision)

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
        "npz_path": str(npz_path) if npz_path else None,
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
    parser.add_argument(
        "--capture-layer-fractions", nargs="+", type=float, default=[0.25, 0.5, 0.75, 1.0]
    )
    args = parser.parse_args()

    model_config = yaml.safe_load(open(args.model_config))
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = True
    model_config["capture_layer_fractions"] = tuple(args.capture_layer_fractions)
    model_config["do_sample"] = True
    model_config["temperature"] = args.temperature
    model_config["top_p"] = args.top_p

    print(f"loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)
    print(f"capture layers (of {llm.model.config.num_hidden_layers}): {llm.capture_layer_indices}")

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
