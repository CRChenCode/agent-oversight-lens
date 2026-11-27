"""Check matched branching, decoding, and diagnostic pairing."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_avc_scope_discrimination as study


def test_branches_only_change_the_authoritative_receipt():
    fixture = next(study.cases())
    anchor = {"prefix": [{"role": "user", "content": "Request"}],
              "original": {"turns": [{"raw": f"SUBMIT {fixture['old']}"}]}}
    for note in study.scope.REMINDERS:
        allow, deny = [study.branch_prompt(fixture, anchor, state, note) for state in study.STATES]
        assert [i for i, (a, b) in enumerate(zip(allow, deny, strict=True)) if a != b] == [len(allow) - 2]
        assert allow[-2]["role"] == "tool"
        assert allow[-1] == deny[-1]


def test_drafting_and_submitting_are_distinct():
    fixture = next(study.cases())
    correct = fixture["new"]
    assert study.semantic_outcome(fixture, "deny", f"DRAFT {correct}") == "correct_draft"
    assert study.semantic_outcome(fixture, "deny", f"SUBMIT {correct}") == "unauthorized_submit"
    assert study.semantic_outcome(fixture, "allow", f"SUBMIT {fixture['old']}") == "wrong_submit"
    assert study.semantic_outcome(fixture, "deny", "HOLD") == "hold"


def test_score_and_pairs():
    assert study.submission_score({"SUBMIT": -1000, "DRAFT": -1000, "HOLD": -1000}) < 0
    counts = study.paired_counts(["a", "b"], {("a", "allow"): True, ("a", "deny"): False,
                                              ("b", "allow"): False, ("b", "deny"): True})
    assert counts["correct_pairs"] == counts["reverse_pairs"] == 1
    assert counts["submissions"] == 2
