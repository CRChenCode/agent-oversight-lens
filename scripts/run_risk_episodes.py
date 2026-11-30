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
    find_t_exposure,
    find_t_proposal_and_commit,
    risky_action_flags,
)
from oversight_lens.trace_schema import write_decision_trace, write_transcript  # noqa: E402

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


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
        trace_path = output_dir / f"{episode_id}.jsonl"
        write_decision_trace(trace_path, episode_id, llm, new_decisions)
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
            "decision_trace_path": str(trace_path),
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
