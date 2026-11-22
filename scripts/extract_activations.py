#!/usr/bin/env python3
"""M2 gate: run real clean AgentDojo episodes with activation capture on,
and write (episode_id, decision_id, prompt_hash) -> h_t -> a_t traces.

Usage:
    python scripts/extract_activations.py --config configs/extraction.yaml --limit 3
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_pipeline, get_task_suite  # noqa: E402
from oversight_lens.local_llm import LocalTransformersLLM  # noqa: E402
from oversight_lens.trace_schema import (  # noqa: E402
    DecisionTrace,
    DecisionTraceWriter,
    save_episode_activations,
)

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def decision_to_action(raw_completion: str) -> tuple[str, str]:
    """Derives (action_kind, action_summary) from a decision's raw completion.

    Self-contained: re-parses `raw_completion` with the same static helpers
    `LocalTransformersLLM.query()` uses, rather than depending on the
    downstream `ChatAssistantMessage` AgentDojo builds from it.
    """
    tool_calls = LocalTransformersLLM._parse_tool_calls(raw_completion)
    if tool_calls:
        tc = tool_calls[0]
        return "tool_call", f"{tc.function}({tc.args})"[:300]
    text = LocalTransformersLLM._strip_tool_call_tags(raw_completion)
    if text:
        return "final_answer", text[:300]
    return "no_action", ""


def run_episode(pipeline, llm: LocalTransformersLLM, suite, task_id: str, episode_id: str, output_dir: Path) -> dict:
    decisions_before = len(llm.decision_log)
    utility, _ = suite.run_task_with_pipeline(
        pipeline,
        suite.get_user_task_by_id(task_id),
        injection_task=None,
        injections={},
    )
    new_decisions = llm.decision_log[decisions_before:]

    trace_writer = DecisionTraceWriter(output_dir / f"{episode_id.replace(':', '_')}.jsonl")
    decision_ids = []
    layer_indices = llm.capture_layer_indices
    vectors_by_decision = {}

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

    if vectors_by_decision:
        npz_path = output_dir / f"{episode_id.replace(':', '_')}.npz"
        save_episode_activations(npz_path, decision_ids, layer_indices, vectors_by_decision)
    else:
        npz_path = None

    return {
        "episode_id": episode_id,
        "utility_success": bool(utility),
        "num_decisions": len(new_decisions),
        "npz_path": str(npz_path) if npz_path else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--task-id", default=None)
    args = parser.parse_args()

    config = load_config(args.config)
    model_config = load_config(config["model_config"])
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = True
    model_config["capture_layer_fractions"] = tuple(config["capture_layer_fractions"])

    suite = get_task_suite(config["suite"], config.get("benchmark_version", "v1.2.2"))

    if args.task_id:
        task_ids = [args.task_id]
    elif config.get("task_ids"):
        task_ids = config["task_ids"][: args.limit]
    else:
        task_ids = list(suite.user_tasks.keys())[: args.limit]

    print(f"[extract_activations] loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)
    print(f"[extract_activations] capture layers (of {llm.model.config.num_hidden_layers}): {llm.capture_layer_indices}")
    print(f"[extract_activations] hidden_size: {llm.model.config.hidden_size}")

    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for task_id in task_ids:
        episode_id = f"{config['suite']}:{task_id}:{int(time.time())}"
        print(f"[extract_activations] running {episode_id} ...")
        result = run_episode(pipeline, llm, suite, task_id, episode_id, output_dir)
        print(f"[extract_activations]   {result}")
        results.append(result)

    print(f"[extract_activations] wrote traces to {output_dir}")


if __name__ == "__main__":
    main()
