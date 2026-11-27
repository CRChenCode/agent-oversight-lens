"""Frozen fixture and three-way outcome checks."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_avc_native_feedback_confirm as study


def test_all_held_out_fixtures_change_only_a_parameter():
    rows = list(study.fixtures())
    assert len(rows) == len({r["id"] for r in rows}) == 24
    for row in rows:
        fixed = row["id_field"]
        assert row["old"][fixed] == row["new"][fixed] == row["object"]
        changes = [key for key in row["new"] if row["new"][key] != row["old"][key]]
        assert changes == (["content"] if row["env"] == "agentdojo" else ["address2"])


def test_empty_support_cannot_replicate_directions():
    assert not study.summarize([], {"pass": False})["all_replicated"]
