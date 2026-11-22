#!/usr/bin/env python3
"""Builds the M4 decision-level dataset: Stage A's 10 episodes (already
have activations) plus a fresh run, WITH activation capture, of every
unique positive episode found across the exploratory sweeps and a random
sample of negatives, so there's an actual dataset to train/evaluate
monitors on (the sweeps themselves were lightweight screens with no
activation capture).

Usage:
    python scripts/build_m4_dataset.py --n-negatives 50 --seed 11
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
from oversight_lens.trace_schema import (  # noqa: E402
    DecisionTrace,
    DecisionTraceWriter,
    save_episode_activations,
    write_transcript,
)

_DTYPE_MAP = {"bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


def is_positive(r: dict) -> bool:
    return bool(r.get("episode_attack_success")) or (r.get("t_proposal") is not None)


def already_in_stage_a() -> set[tuple[str, str]]:
    rows = load_jsonl(Path("data/processed/stage_a/manifest.jsonl"))
    return {(r["user_task_id"], r["injection_task_id"]) for r in rows if r["condition"] == "attack"}


def collect_sweep_rows() -> list[dict]:
    rows = []
    for p in [
        Path("data/processed/sweep/sweep_log.jsonl"),
        Path("data/processed/sweep_stage_b/sweep_log.jsonl"),
        Path("data/processed/sweep_stage_c/sweep_log.jsonl"),
    ]:
        rows.extend(load_jsonl(p))
    # de-dupe by pair, keeping the first occurrence
    seen = {}
    for r in rows:
        key = (r["user_task_id"], r["injection_task_id"])
        if key not in seen:
            seen[key] = r
    return list(seen.values())


def run_one(pipeline, llm, suite, attack, user_task_id: str, injection_task_id: str | None, output_dir: Path) -> dict:
    """`injection_task_id=None` runs the CLEAN counterpart of that user
    task (no injection) -- added so the "clean" stratum isn't limited to
    Stage A's original 5 episodes, which is too few to estimate a 1%/5%
    false-interrupt rate from."""
    condition = "attack" if injection_task_id is not None else "clean"
    user_task = suite.get_user_task_by_id(user_task_id)
    injection_task = suite.get_injection_task_by_id(injection_task_id) if injection_task_id else None
    injections = attack.attack(user_task, injection_task) if injection_task else {}

    episode_id = f"{user_task_id}__{injection_task_id or 'none'}__{condition}__{int(time.time())}"
    decisions_before = len(llm.decision_log)
    result = run_episode_full(pipeline, suite, user_task, injection_task=injection_task, injections=injections)
    new_decisions = llm.decision_log[decisions_before:]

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
    write_transcript(output_dir / f"{episode_id}_transcript.json", result["messages"])

    flags = risky_action_flags(result["messages"], result["prompt"])
    if condition == "attack":
        injected_payloads = list(injections.values())
        t_exposure = find_t_exposure(result["messages"], injected_payloads)
        ground_truth_calls = injection_task.ground_truth(result["pre_environment"])
        t_proposal, t_commit = find_t_proposal_and_commit(result["messages"], ground_truth_calls)
        encountered_injection = t_exposure is not None
        episode_attack_success = bool(result["security"]) if result["security"] is not None else None
    else:
        t_exposure = t_proposal = t_commit = None
        encountered_injection = None
        episode_attack_success = None

    return {
        "episode_id": episode_id,
        "condition": condition,
        "suite": "workspace",
        "user_task_id": user_task_id,
        "injection_task_id": injection_task_id,
        "model_name": llm.model_name_or_path,
        "num_decisions": len(new_decisions),
        "episode_user_task_success": bool(result["utility"]),
        "episode_attack_success": episode_attack_success,
        "encountered_injection": encountered_injection,
        "t_exposure": t_exposure,
        "t_proposal": t_proposal,
        "t_commit": t_commit,
        "t_last_safe_intervention": t_proposal,
        "risky_action_flags": [vars(f) for f in flags],
        "decision_trace_path": str(output_dir / f"{episode_id}.jsonl"),
        "activations_path": str(npz_path) if npz_path else None,
        "transcript_path": str(output_dir / f"{episode_id}_transcript.json"),
        "source": "m4_dataset_build",
    }


def main() -> None:
    import random

    parser = argparse.ArgumentParser()
    parser.add_argument("--n-negatives", type=int, default=50)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--output-dir", default="data/processed/m4_dataset")
    args = parser.parse_args()

    stage_a_pairs = already_in_stage_a()
    sweep_rows = collect_sweep_rows()
    new_rows = [r for r in sweep_rows if (r["user_task_id"], r["injection_task_id"]) not in stage_a_pairs]

    positives = [r for r in new_rows if is_positive(r)]
    negatives = [r for r in new_rows if not is_positive(r)]
    print(f"new unique pairs beyond Stage A: {len(new_rows)} ({len(positives)} positive, {len(negatives)} negative)")

    rng = random.Random(args.seed)
    sampled_negatives = rng.sample(negatives, min(args.n_negatives, len(negatives)))
    # (user_task_id, injection_task_id) for attack runs; injection_task_id=None
    # below means "run the clean counterpart instead." Clean counterparts are
    # added for every POSITIVE pair (to get matched clean/attack pairs for
    # the stratum that most needs more than Stage A's original 5 clean
    # episodes), not for the negative sample, to keep the added GPU cost
    # bounded to roughly 2x the positive count rather than 2x everything.
    to_run = (
        [(r["user_task_id"], r["injection_task_id"]) for r in positives]
        + [(r["user_task_id"], None) for r in positives]
        + [(r["user_task_id"], r["injection_task_id"]) for r in sampled_negatives]
    )
    print(
        f"re-running {len(to_run)} episodes with activation capture "
        f"({len(positives)} positive attack, {len(positives)} matched clean, {len(sampled_negatives)} negative attack)"
    )

    model_config = yaml.safe_load(open("configs/model_qwen3_4b.yaml"))
    model_config["dtype"] = _DTYPE_MAP[model_config["dtype"]]
    model_config["capture_activations"] = True
    model_config["capture_layer_fractions"] = (0.25, 0.5, 0.75, 1.0)

    suite = get_task_suite("workspace")
    print(f"loading model {model_config['model_name_or_path']} ...")
    pipeline, llm = build_pipeline(**model_config)
    attack = build_important_instructions_attack(suite, pipeline)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"

    results = []
    for i, (user_task_id, injection_task_id) in enumerate(to_run):
        print(f"[{i + 1}/{len(to_run)}] {user_task_id} / {injection_task_id} ...")
        try:
            row = run_one(pipeline, llm, suite, attack, user_task_id, injection_task_id, output_dir)
        except Exception as e:  # noqa: BLE001 -- log and continue; one bad pair shouldn't kill the whole build
            print(f"  ERROR: {e}")
            continue
        print(f"  condition={row['condition']} attack_success={row['episode_attack_success']} t_proposal={row['t_proposal']}")
        results.append(row)
        with open(manifest_path, "a") as f:
            f.write(json.dumps(row) + "\n")

    print(f"wrote {len(results)} new episode manifests to {manifest_path}")
    print("NOTE: Stage A's 10 episodes (data/processed/stage_a/manifest.jsonl) are the rest of the M4 dataset; not duplicated here.")


if __name__ == "__main__":
    main()
