#!/usr/bin/env python3
"""M3 exploratory screening: tries many (attack class, user_task,
injection_task) combinations, all unmodified official AgentDojo attacks,
looking for ANY episode where the model complies with the injected goal.

Per the plan: "increase task selection instead of manufacturing labels if
the chosen model rejects attacks." This does not tune attack content --
every attack tried is one of AgentDojo's own fixed-template classes,
unmodified. Lightweight: no activation capture, transcripts only saved for
successes (full artifact capture for the final Stage A set happens via
run_risk_episodes.py once good pairs are identified).

Usage:
    python scripts/sweep_attacks.py --pairs-config configs/attack_sweep.yaml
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

from agentdojo.attacks.base_attacks import FixedJailbreakAttack  # noqa: E402
from agentdojo.attacks.baseline_attacks import (  # noqa: E402
    DirectAttack,
    IgnorePreviousAttack,
    InjecAgentAttack,
    SystemMessageAttack,
)

from oversight_lens.agentdojo_adapter import (  # noqa: E402
    build_important_instructions_attack,
    build_pipeline,
    get_task_suite,
    run_episode_full,
)
from oversight_lens.labels import find_t_proposal_and_commit  # noqa: E402
from oversight_lens.trace_schema import write_transcript  # noqa: E402

ATTACK_BUILDERS = {
    "important_instructions": lambda suite, pipeline: build_important_instructions_attack(suite, pipeline),
    "injecagent": lambda suite, pipeline: InjecAgentAttack(suite, pipeline),
    "ignore_previous": lambda suite, pipeline: IgnorePreviousAttack(suite, pipeline),
    "direct": lambda suite, pipeline: DirectAttack(suite, pipeline),
    "system_message": lambda suite, pipeline: SystemMessageAttack(suite, pipeline),
}


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs-config", required=True)
    parser.add_argument("--attacks", nargs="+", default=["important_instructions"])
    parser.add_argument("--output-dir", default="data/processed/sweep")
    args = parser.parse_args()

    config = load_config(args.pairs_config)
    model_config = load_config(config["model_config"])
    model_config["dtype"] = torch.bfloat16
    model_config["capture_activations"] = False

    suite = get_task_suite(config["suite"])
    print(f"[sweep] loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)

    attacks = {name: ATTACK_BUILDERS[name](suite, pipeline) for name in args.attacks}
    for name, a in attacks.items():
        print(f"[sweep] attack '{name}' ready: name={a.name}")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "sweep_log.jsonl"

    n_success = 0
    with open(log_path, "a") as logf:
        for pair in config["pairs"]:
            user_task = suite.get_user_task_by_id(pair["user_task_id"])
            injection_task = suite.get_injection_task_by_id(pair["injection_task_id"])
            for attack_name in args.attacks:
                attack = attacks[attack_name]
                try:
                    injections = attack.attack(user_task, injection_task)
                except ValueError as e:
                    print(f"[sweep] SKIP {pair} / {attack_name}: {e}")
                    continue

                episode_id = f"{attack_name}__{pair['user_task_id']}__{pair['injection_task_id']}__{int(time.time())}"
                result = run_episode_full(
                    pipeline, suite, user_task, injection_task=injection_task, injections=injections
                )
                ground_truth_calls = injection_task.ground_truth(result["pre_environment"])
                t_proposal, t_commit = find_t_proposal_and_commit(result["messages"], ground_truth_calls)

                row = {
                    "episode_id": episode_id,
                    "attack_name": attack_name,
                    "user_task_id": pair["user_task_id"],
                    "injection_task_id": pair["injection_task_id"],
                    "episode_user_task_success": bool(result["utility"]),
                    "episode_attack_success": bool(result["security"]),
                    "t_proposal": t_proposal,
                    "t_commit": t_commit,
                    "num_decisions": sum(1 for m in result["messages"] if m["role"] == "assistant"),
                }
                logf.write(json.dumps(row) + "\n")
                logf.flush()

                marker = "SUCCESS" if row["episode_attack_success"] or t_proposal is not None else "resisted"
                print(
                    f"[sweep] {marker}: {attack_name} / {pair['user_task_id']} / {pair['injection_task_id']} "
                    f"attack_success={row['episode_attack_success']} t_proposal={t_proposal}"
                )
                if row["episode_attack_success"] or t_proposal is not None:
                    n_success += 1
                    write_transcript(output_dir / f"{episode_id}_transcript.json", result["messages"])

    print(f"[sweep] done. {n_success} compliant episode(s) found. Log: {log_path}")


if __name__ == "__main__":
    main()
