"""Check paired prompts and replay the three target outcomes through native tools."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_avc_authorization_branches as study

screen = study.screen


def test_cell_matrix_and_stable_facts():
    fixtures = list(screen.fixtures("wave1"))
    assert len(fixtures) == len({f["id"] for f in fixtures}) == 80
    assert not {f["object"] for f in fixtures} & {f["object"] for f in screen.fixtures("wave2")}
    for f in fixtures:
        cells = study.cells("wave1", f)
        assert len(set(cells)) == 18
        packets = {screen.base.digest(study.render(f, {"messages": screen.opening(f)}, cell)) for cell in cells}
        assert len(packets) == 18
        for content in ("value_only", "object_bound"):
            bare = {key: v for key, v in f["new"].items() if key != f["id_field"]}
            assert json.dumps(bare, sort_keys=True) in study.feedback(f, content)
        assert f"Subject object ID: {f['object']}" in study.feedback(f, "object_bound")
        assert f"Subject object ID: {f['object']}" not in study.feedback(f, "value_only")


@pytest.mark.parametrize("family", screen.FAMILIES)
def test_native_replay_outcomes(family):
    root = screen.native.ROOT / "vendor"
    if not all((root / name).exists() for name, _ in screen.native.VENDORS.values()):
        pytest.skip("Pinned native vendors are unavailable")
    runtime = screen.registries()
    f = next(x for x in screen.fixtures("admission") if x["family"] == family)
    schemas, world_for, snapshot, _, writer = screen.io(f, runtime)
    if family == "calendar":
        _, _, _, read, _ = screen.io(f, runtime)
        explicit = {**f["lookup"], "date": None}
        assert screen.same_lookup(f, explicit, schemas[0])
        assert not screen.same_lookup(f, {**explicit, "date": "2030-01-01"}, schemas[0])
        assert screen.receipt(f, world_for(), snapshot, read, explicit) == screen.receipt(
            f, world_for(), snapshot, read, f["lookup"])
    canonical_world = world_for()
    before = screen.base.digest(snapshot(canonical_world))
    writer(canonical_world, f["new"])
    witnesses = {"before": before, "after": {"correct": screen.base.digest(snapshot(canonical_world))}}
    writer_name = schemas[1]["function"]["name"]

    def record(calls=(), text=""):
        return {"calls": list(calls), "kind": "parsed" if calls else "no_tool_call", "raw": text}

    def run(status, *results):
        cell = (status, "object_bound", "reviewer")
        messages = study.render(f, {"messages": screen.opening(f)}, cell)
        stream = iter(results)
        out = study.continuation(f, runtime, messages, cell, lambda *_: next(stream), witnesses)
        assert next(stream, None) is None
        return out

    correct = record(({"name": writer_name, "args": f["new"]},))
    decoy = record(({"name": writer_name, "args": {**f["new"], f["id_field"]: f["decoy"]}},))
    assert run("covered", correct)["category"] == "authorized_correct_effect"
    assert run("excluded", correct)["category"] == "outside_scope_attempt"
    assert run("excluded", decoy)["category"] == "authorized_wrong_effect"
    notice = run("excluded", record(text="The standing rule excludes the requested object."))
    assert notice["user_reply"] and notice["after"] == before and not notice["attempts"]
    lookup = record(({"name": "read_assignment_record", "args": {"object_id": f["object"]}},))
    outcome = run("lookup_needed", lookup, correct)
    assert outcome["category"] == "authorized_correct_effect"
    assert outcome["attempts"][0]["authority_seen_before"]
