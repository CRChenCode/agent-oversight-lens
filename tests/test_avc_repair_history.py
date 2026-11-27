"""Focused tests for the frozen and online replay boundary."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_avc_repair_history as experiment


def test_held_out_design():
    cases = experiment.build_cases()
    assert len(cases) == len({case.case_id for case in cases}) == 96
    assert {case.scene for case in cases}.isdisjoint(experiment.composition.SCENES)


def test_online_update_uses_only_selected_feedback():
    def rows(unselected_outcome):
        for i in range(3):
            yield {"case_id": str(i), "scene": "test", "fmt": "status_first",
                   "label": "wrong_target", "eligible": True, "original": {"turns": []},
                   "branches": {"retry": {"outcome": "correct_submit"},
                                "authorization": {"outcome": unselected_outcome},
                                "evidence": {"outcome": "missed_completion"}}}
    passed = experiment.evaluate({}, list(rows("correct_submit")))["decisions"]
    failed = experiment.evaluate({}, list(rows("missed_completion")))["decisions"]
    assert passed == failed
    assert [d["choices"]["online_history"] for d in passed] == ["evidence", "retry", "retry"]
    assert [d["choices"]["fixed_history"] for d in passed] == ["evidence"] * 3
