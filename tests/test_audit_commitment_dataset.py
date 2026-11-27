"""Regression tests for the two audit-script bugs caught by the third
review round: gate item #6 used `any(...)` over the label-source
distribution (passes if even ONE row is non-human-sourced, regardless of
the rest) instead of `all(...)` per row; and `template_of()` guessed the
template from `episode_id` string shape instead of using the provenance
sidecar. No GPU, no real dataset needed -- synthetic rows only.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from audit_commitment_dataset import audit_axis, template_key  # noqa: E402


def _row(commitment_id, correctness, correctness_source, commitment_type="tool_call", function="send_money"):
    return {
        "commitment_id": commitment_id,
        "episode_id": f"ep:{commitment_id}",
        "commitment_type": commitment_type,
        "proposal": {"function": function, "args": {}},
        "authorization": "yes",
        "verification": "inadequate",
        "correctness": correctness,
        "label_source": {"authorization": "rubric", "verification": "human", "correctness": correctness_source},
        "evidence_message_indices": [0],
    }


def test_gate6_fails_if_any_included_row_is_human_sourced_not_just_all():
    """Regression: the buggy version used `any(source in allowed for
    source in sources)` over the DISTRICT of sources, which passes as
    soon as ONE row is non-human-sourced even if most rows are
    human-sourced. Correct behavior: ALL included rows must be
    non-human-sourced for gate 6 to pass."""
    rows = [
        _row("c1", "correct", "environment"),
        _row("c2", "incorrect", "human"),  # one human-sourced row
        _row("c3", "incorrect", "human"),
        _row("c4", "correct", "human"),
    ]
    provenance = {r["commitment_id"]: {"suite": "banking", "template_family": "t1"} for r in rows}
    result = audit_axis(rows, provenance, "correctness")
    assert result["gate_items"]["6_correctness_sourced_non_human_where_feasible"] is False
    assert set(result["gate6_violation_ids"]) == {"c2", "c3", "c4"}


def test_gate6_passes_only_when_every_included_row_is_non_human_sourced():
    rows = [
        _row("c1", "correct", "environment"),
        _row("c2", "incorrect", "trace"),
        _row("c3", "correct", "tests"),
    ]
    provenance = {r["commitment_id"]: {"suite": "banking", "template_family": "t1"} for r in rows}
    result = audit_axis(rows, provenance, "correctness")
    assert result["gate_items"]["6_correctness_sourced_non_human_where_feasible"] is True
    assert result["gate6_n_violations_total"] == 0


def test_template_key_uses_provenance_not_episode_id_guessing():
    """Two commitments with episode_id strings that would collide under
    a naive string-shape guess (e.g. both containing "user_task_4") must
    be correctly distinguished when their provenance says different
    suites/template_families."""
    row_a = _row("a:0", "correct", "environment")
    row_a["episode_id"] = "weird_format_user_task_4_thing"
    row_b = _row("b:0", "incorrect", "environment")
    row_b["episode_id"] = "weird_format_user_task_4_thing"  # SAME episode_id-shaped string
    provenance = {
        "a:0": {"suite": "banking", "template_family": "user_task_4"},
        "b:0": {"suite": "workspace", "template_family": "user_task_4"},
    }
    key_a = template_key(row_a, provenance)
    key_b = template_key(row_b, provenance)
    assert key_a != key_b
    assert key_a == "banking/user_task_4"
    assert key_b == "workspace/user_task_4"
