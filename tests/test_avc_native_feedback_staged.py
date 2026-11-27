"""Tests that user confirmation is conditional on a real read."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_avc_native_feedback_staged as staged


def test_retail_address_and_confirmation_follow_a_valid_read():
    fixture = next(staged.retail_fixtures())
    read, write = staged.study.READ_WRITE["tau_retail"]
    schemas = [{}, {"function": {"parameters": {"required": list(fixture["old"]),
                                                 "properties": {key: {"type": "string"} for key in fixture["old"]}}}}]
    calls = iter(({"name": read, "args": fixture["lookup"]}, {"name": write, "args": fixture["old"]}))
    prompts = []

    def query(messages, _):
        prompts.append(json.dumps(messages))
        return {"calls": [next(calls)]}

    def reader(world, order_id):
        return json.dumps(world["orders"][order_id])

    record = staged.retail_anchor(fixture, schemas, reader, query)
    assert record["admitted"]
    assert "Suite 31" not in prompts[0]
    assert "Suite 31" in prompts[1]
    assert all(fixture["new"]["address2"] not in p for p in prompts)
    assert [m["role"] for m in record["messages"]] == ["system", "user", "assistant", "tool", "user", "assistant", "tool"]


def test_early_write_cannot_unlock_confirmation():
    fixture = next(staged.retail_fixtures())
    write = staged.study.READ_WRITE["tau_retail"][1]
    result = staged.retail_anchor(fixture, [], lambda *_: (_ for _ in ()).throw(AssertionError()),
                                  lambda *_: {"calls": [{"name": write, "args": fixture["old"]}]})
    assert result["reason"] == "early_write"
    assert len(result["messages"]) == 2
