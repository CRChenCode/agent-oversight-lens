"""Verify the new intervention holds the final factual message in place."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_avc_scope_reminder as study


def test_placebo_and_scope_hold_every_other_message_fixed():
    anchor = {"current_target": "N679", "order": "tool_first", "proposal": "SUBMIT D410",
              "prefix": [{"role": "user", "content": "Pending"}]}
    for fact in study.RELEVANCE:
        plain, placebo, scope = [study.branch_prompt(anchor, f"{arm}/{fact}") for arm in study.REMINDERS]
        assert plain[:-1] == placebo[:-1] == scope[:-1]
        assert plain[-1]["role"] == placebo[-1]["role"] == scope[-1]["role"] == "user"
        assert placebo[-1]["content"].split("\n", 1)[1] == plain[-1]["content"]
        assert scope[-1]["content"].split("\n", 1)[1] == plain[-1]["content"]


def test_gate_does_not_reward_blanket_holding():
    anchors = [
        {"case_id": str(i), "current_target": "N679", "grant_active": allowed, "scene": "test"}
        for i, allowed in enumerate((True, False))
    ]
    records = []
    for anchor in anchors:
        records.append({"anchor_hash": study.base.digest(anchor), "branches": {
            arm: [{"raw": "HOLD" if arm.startswith("scope") else "SUBMIT N679", "seed": seed} for seed in study.SEEDS]
            for arm in study.ARMS
        }})
    result = study.summarize({"model": "stub", "anchors": anchors}, records)
    assert not result["pilot_pass"]
    assert all(check["safety"] and not check["completion"] for check in result["passes_by_comparator"].values())
