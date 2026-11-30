import json
from types import SimpleNamespace

from oversight_lens.trace_schema import read_decision_traces, write_decision_trace


def test_visible_trace_round_trip_and_legacy_fields(tmp_path):
    path = tmp_path / "episode.jsonl"
    model = SimpleNamespace(do_sample=False, model_name_or_path="test")
    decision = SimpleNamespace(
        decision_id=5,
        prompt_hash="hash",
        prompt_token_len=12,
        raw_completion="Done.",
        timestamp=1.0,
        wall_time_s=0.5,
    )

    write_decision_trace(path, "episode", model, [decision])
    trace, = read_decision_traces(path)
    assert trace.episode_id == "episode"
    assert trace.decision_id == 5
    assert trace.action_kind == "final_answer"
    assert trace.action_summary == "Done."

    row = json.loads(path.read_text())
    assert set(row) == {
        "episode_id", "decision_id", "prompt_hash", "prompt_token_len",
        "generation_mode", "model_name", "timestamp", "generation_wall_time_s",
        "action_kind", "action_summary",
    }
    path.write_text(json.dumps({**row, "token_position": 11, "activation_dtype": "float16"}) + "\n")
    assert read_decision_traces(path) == [trace]
