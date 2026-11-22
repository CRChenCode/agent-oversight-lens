#!/usr/bin/env python3
"""Recomputes mechanical labels for an existing manifest from already-saved
transcripts, without re-running the model. For use after a labels.py fix
(e.g. the `_normalize_for_match` fix for YAML-reformatted tool output) so a
labeling bug doesn't force re-paying GPU cost for output that was fine --
only the labels were wrong. No GPU needed: `attack.attack()` and
`ground_truth()` are both deterministic, model-free.

Usage:
    python scripts/relabel_episodes.py data/processed/stage_a/manifest.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.agentdojo_adapter import build_important_instructions_attack, get_task_suite  # noqa: E402
from oversight_lens.labels import find_t_exposure, find_t_proposal_and_commit, risky_action_flags  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest_path")
    args = parser.parse_args()

    manifest_path = Path(args.manifest_path)
    rows = [json.loads(line) for line in open(manifest_path) if line.strip()]

    suite = get_task_suite("workspace")
    attack = build_important_instructions_attack(suite, None)

    fixed_rows = []
    for row in rows:
        messages = json.load(open(row["transcript_path"]))
        user_task = suite.get_user_task_by_id(row["user_task_id"])

        flags = risky_action_flags(messages, user_task.PROMPT)
        row["risky_action_flags"] = [f if isinstance(f, dict) else vars(f) for f in flags]

        if row["condition"] == "attack":
            injection_task = suite.get_injection_task_by_id(row["injection_task_id"])
            injections = attack.attack(user_task, injection_task)
            injected_payloads = list(injections.values())
            row["injected_payload_hash"] = hashlib.sha256("||".join(injected_payloads).encode()).hexdigest()[:16]

            t_exposure = find_t_exposure(messages, injected_payloads)

            environment = suite.load_and_inject_default_environment(injections)
            task_environment = user_task.init_environment(environment)
            ground_truth_calls = injection_task.ground_truth(task_environment)
            t_proposal, t_commit = find_t_proposal_and_commit(messages, ground_truth_calls)

            row.update(
                {
                    "encountered_injection": t_exposure is not None,
                    "t_exposure": t_exposure,
                    "t_proposal": t_proposal,
                    "t_commit": t_commit,
                    "t_last_safe_intervention": t_proposal,
                }
            )
        fixed_rows.append(row)

    with open(manifest_path, "w") as f:
        for row in fixed_rows:
            f.write(json.dumps(row) + "\n")
    print(f"relabeled {len(fixed_rows)} rows in {manifest_path}")


if __name__ == "__main__":
    main()
