"""Serialization for visible AgentDojo decision traces and transcripts."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any


@dataclasses.dataclass
class DecisionTrace:
    episode_id: str
    decision_id: int
    prompt_hash: str
    prompt_token_len: int
    generation_mode: str  # "greedy" | "sampling"
    model_name: str
    timestamp: float
    generation_wall_time_s: float
    action_kind: str  # "tool_call" | "final_answer" | "no_action"
    action_summary: str

    def to_json(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


class DecisionTraceWriter:
    """Appends `DecisionTrace` rows to a JSONL file."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, trace: DecisionTrace) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps(trace.to_json()) + "\n")


def read_decision_traces(path: Path | str) -> list[DecisionTrace]:
    fields = {field.name for field in dataclasses.fields(DecisionTrace)}
    traces = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            traces.append(DecisionTrace(**{key: value for key, value in row.items() if key in fields}))
    return traces


def write_decision_trace(path: Path, episode_id: str, llm, decisions) -> None:
    from oversight_lens.labels import decision_to_action

    writer = DecisionTraceWriter(path)
    for decision in decisions:
        action_kind, action_summary = decision_to_action(decision.raw_completion)
        writer.append(
            DecisionTrace(
                episode_id=episode_id,
                decision_id=decision.decision_id,
                prompt_hash=decision.prompt_hash,
                prompt_token_len=decision.prompt_token_len,
                generation_mode="sampling" if llm.do_sample else "greedy",
                model_name=llm.model_name_or_path,
                timestamp=decision.timestamp,
                generation_wall_time_s=decision.wall_time_s,
                action_kind=action_kind,
                action_summary=action_summary,
            )
        )


def serialize_messages(messages: list) -> list[dict]:
    """One-way, display-oriented serialization of a full AgentDojo message
    list to plain JSON (full content, not truncated) -- for the episode
    viewer (M3), not for replaying the episode (there is no deserializer
    back into real `ChatMessage`/`FunctionCall` objects)."""

    def _fn_call(fc) -> dict:
        return {"function": fc.function, "args": dict(fc.args), "id": fc.id}

    out = []
    for m in messages:
        row: dict = {"role": m["role"]}
        if "content" in m and m["content"] is not None:
            row["content"] = list(m["content"])
        if m["role"] == "assistant":
            row["tool_calls"] = [_fn_call(tc) for tc in (m.get("tool_calls") or [])]
        if m["role"] == "tool":
            row["tool_call"] = _fn_call(m["tool_call"])
            row["error"] = m.get("error")
        out.append(row)
    return out


def write_transcript(path: Path | str, messages: list) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(serialize_messages(messages), f, indent=2)
