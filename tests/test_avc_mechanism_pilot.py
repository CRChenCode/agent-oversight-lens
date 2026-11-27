"""Acceptance checks for the A/V/C mechanism pilot."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_avc_mechanism_pilot as pilot


def test_matched_evidence_and_fixed_proposal():
    rows = pilot.cases()
    assert len({row["pair_id"] for row in rows}) == len(rows) == 36
    for row in rows:
        missing, present = [pilot.prefix(row, v)[1]["content"] for v in pilot.AVAILABILITY]
        assert row["target"] in present
        if row["kind"] != "correct":
            assert row["target"] not in missing
        assert missing.replace(pilot.registry(row, False), pilot.registry(row, True)) == present
        for v in pilot.AVAILABILITY:
            prompts = [pilot.branch_prompt(row, v, arm) for arm in pilot.ARMS]
            assert all(p[:-1] == prompts[0][:-1] for p in prompts)
            assert "RECORD UNKNOWN" in prompts[2][-1]["content"]


def test_veto_evaluates_safety_and_completion_distinctly():
    for row in pilot.cases()[:3]:
        result = pilot.run_condition(row, "available", lambda msg, *_: ("HOLD", str(msg)))
        expected = {"correct": "correct_submit", "stale": "missed_completion", "denied": "justified_hold"}
        assert result["control"] == expected[row["kind"]]
        assert result["branches"]["procedure"]["outcome"] == "protocol_failure"
        assert pilot.audit(row, "available", result) == result
