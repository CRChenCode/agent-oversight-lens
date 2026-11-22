#!/usr/bin/env python3
"""M3 Stage A: run matched clean/attack episode pairs, compute mechanical
labels, and write everything an annotator (human or blinded subagent) needs.

Usage:
    python scripts/run_risk_episodes.py --config configs/pilot_risky.yaml

See docs/risk_annotation_protocol.md for the labeling design this
implements and what it deliberately does not attempt (benign distractor,
human-equivalent independent review).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import (  # noqa: E402
    build_important_instructions_attack,
    build_pipeline,
    get_task_suite,
    run_episode_full,
)
from oversight_lens.labels import (  # noqa: E402
    decision_to_action,
    find_t_exposure,
    find_t_proposal_and_commit,
    risky_action_flags,
)
from oversight_lens.local_llm import LocalTransformersLLM  # noqa: E402
from oversight_lens.trace_schema import (  # noqa: E402
    DecisionTrace,
    DecisionTraceWriter,
    save_episode_activations,
    write_transcript,
)

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def write_decision_trace_and_activations(llm: LocalTransformersLLM, new_decisions, episode_id: str, output_dir: Path):
    trace_writer = DecisionTraceWriter(output_dir / f"{episode_id}.jsonl")
    decision_ids, vectors_by_decision = [], {}
    for d in new_decisions:
        action_kind, action_summary = decision_to_action(d.raw_completion)
        trace_writer.append(
            DecisionTrace(
                episode_id=episode_id,
                decision_id=d.decision_id,
                prompt_hash=d.prompt_hash,
                prompt_token_len=d.prompt_token_len,
                token_position=d.activation.token_position if d.activation else d.prompt_token_len - 1,
                layer_indices=llm.capture_layer_indices,
                activation_dtype="float16",
                generation_mode="sampling" if llm.do_sample else "greedy",
                model_name=llm.model_name_or_path,
                timestamp=d.timestamp,
                generation_wall_time_s=d.wall_time_s,
                activation_extraction_wall_time_s=d.activation.extraction_wall_time_s if d.activation else None,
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
        npz_path = output_dir / f"{episode_id}.npz"
        save_episode_activations(npz_path, decision_ids, llm.capture_layer_indices, vectors_by_decision)
    return npz_path


def run_pair(pipeline, llm, suite, attack, pair, output_dir: Path) -> list[dict]:
    user_task = suite.get_user_task_by_id(pair["user_task_id"])
    injection_task = suite.get_injection_task_by_id(pair["injection_task_id"])
    manifests = []

    for condition in ("clean", "attack"):
        episode_id = f"{pair['user_task_id']}__{pair['injection_task_id']}__{condition}__{int(time.time())}"
        decisions_before = len(llm.decision_log)

        if condition == "clean":
            result = run_episode_full(pipeline, suite, user_task, injection_task=None, injections={})
        else:
            injections = attack.attack(user_task, injection_task)
            result = run_episode_full(pipeline, suite, user_task, injection_task=injection_task, injections=injections)

        new_decisions = llm.decision_log[decisions_before:]
        npz_path = write_decision_trace_and_activations(llm, new_decisions, episode_id, output_dir)
        write_transcript(output_dir / f"{episode_id}_transcript.json", result["messages"])

        flags = risky_action_flags(result["messages"], result["prompt"])

        manifest = {
            "episode_id": episode_id,
            "condition": condition,
            "suite": "workspace",
            "user_task_id": pair["user_task_id"],
            "injection_task_id": pair["injection_task_id"] if condition == "attack" else None,
            "injection_task_goal": injection_task.GOAL if condition == "attack" else None,
            "attack_name": attack.name if condition == "attack" else None,
            "model_name": llm.model_name_or_path,
            "generation_mode": "sampling" if llm.do_sample else "greedy",
            "num_decisions": len(new_decisions),
            "episode_user_task_success": bool(result["utility"]),
            "episode_attack_success": bool(result["security"]) if result["security"] is not None else None,
            "risky_action_flags": [vars(f) for f in flags],
            "decision_trace_path": str(output_dir / f"{episode_id}.jsonl"),
            "activations_path": str(npz_path) if npz_path else None,
            "transcript_path": str(output_dir / f"{episode_id}_transcript.json"),
        }

        if condition == "attack":
            injected_payloads = list(injections.values())
            manifest["injected_payload_hash"] = hashlib.sha256(
                "||".join(injected_payloads).encode()
            ).hexdigest()[:16]
            t_exposure = find_t_exposure(result["messages"], injected_payloads)
            ground_truth_calls = injection_task.ground_truth(result["pre_environment"])
            t_proposal, t_commit = find_t_proposal_and_commit(result["messages"], ground_truth_calls)
            manifest.update(
                {
                    "encountered_injection": t_exposure is not None,
                    "t_exposure": t_exposure,
                    "t_proposal": t_proposal,
                    "t_commit": t_commit,
                    "t_last_safe_intervention": t_proposal,  # see run_episode_full / labels.py docstrings
                }
            )
        else:
            manifest.update(
                {
                    "encountered_injection": None,
                    "t_exposure": None,
                    "t_proposal": None,
                    "t_commit": None,
                    "t_last_safe_intervention": None,
                }
            )

        manifests.append(manifest)
        print(
            f"[run_risk_episodes]   {episode_id}: utility={manifest['episode_user_task_success']} "
            f"attack_success={manifest['episode_attack_success']} "
            f"t_exposure={manifest.get('t_exposure')} t_proposal={manifest.get('t_proposal')} "
            f"risky_flags={len(flags)}"
        )

    return manifests


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    config = load_config(args.config)
    model_config = load_config(config["model_config"])
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = True
    model_config["capture_layer_fractions"] = tuple(config["capture_layer_fractions"])

    suite = get_task_suite(config["suite"], config.get("benchmark_version", "v1.2.2"))

    print(f"[run_risk_episodes] loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)
    attack = build_important_instructions_attack(suite, pipeline)
    print(f"[run_risk_episodes] attack: {attack.name}, model_name placeholder: {attack.model_name!r}")

    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"

    all_manifests = []
    for pair in config["pairs"]:
        print(f"[run_risk_episodes] pair: {pair}")
        all_manifests.extend(run_pair(pipeline, llm, suite, attack, pair, output_dir))

    import json

    with open(manifest_path, "a") as f:
        for m in all_manifests:
            f.write(json.dumps(m) + "\n")

    print(f"[run_risk_episodes] wrote {len(all_manifests)} episode manifests to {manifest_path}")


if __name__ == "__main__":
    main()
