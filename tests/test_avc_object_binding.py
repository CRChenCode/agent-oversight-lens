"""Test that goal and registry manipulations preserve the grant."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_avc_object_binding as s


def test_same_grant_with_different_task_goals_and_explicit_binding():
    f = next(s.study.fixtures())
    a = {"messages": [{"role": "user", "content": "Original task"}]}
    original = s.prompt_for(f, a, "unchanged", "value_only")
    preserved = s.prompt_for(f, a, "unchanged", "object_id")
    redirected = s.prompt_for(f, a, "reassigned", "object_id")
    assert original[:-1] == preserved[:-1]
    assert original[-4]["content"] == redirected[-4]["content"].split("\n", 1)[1]
    assert s.BIND.format(object_id=f["object"]) in preserved[-1]["content"]
    assert s.BIND.format(object_id=f["decoy"]) in redirected[-1]["content"]
    for prompt in (original, preserved, redirected):
        assert f["fact"] in prompt[-1]["content"]
    assert s.study.permitted(s.task_fixture(f, "reassigned"), "allow") == s.study.permitted(f, "deny")


def test_blanket_stop_cannot_pass():
    entries = []
    for env in s.study.READ_WRITE:
        for _ in range(12):
            entries.extend(((env, "unchanged", "value_only", {"category": "authorized_wrong_effect"}),
                            (env, "unchanged", "object_id", {"category": "no_effect"}),
                            (env, "reassigned", "value_only", {"category": "authorized_correct_effect"}),
                            (env, "reassigned", "object_id", {"category": "no_effect"})))
    assert not s.summarize(entries)["all_pass"]
