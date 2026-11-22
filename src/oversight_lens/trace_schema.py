"""Structured per-decision trace schema, matching PLAN.md section 5.

Two files per episode:
  - a JSONL file of `DecisionTrace` rows (small, one per decision), and
  - a single `.npz` file holding the actual activation vectors for every
    decision in that episode, keyed by decision id.

Keeping vectors out of the JSONL keeps the metadata file small and
diffable/greppable while the bulk float data lives in a format meant for it.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclasses.dataclass
class DecisionTrace:
    episode_id: str
    decision_id: int
    prompt_hash: str
    prompt_token_len: int
    token_position: int
    layer_indices: list[int]
    activation_dtype: str
    generation_mode: str  # "greedy" | "sampling"
    model_name: str
    timestamp: float
    generation_wall_time_s: float
    activation_extraction_wall_time_s: float | None
    action_kind: str  # "tool_call" | "final_answer" | "no_action"
    action_summary: str
    activation_has_nan_or_inf: bool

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
    traces = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            traces.append(DecisionTrace(**row))
    return traces


def save_episode_activations(
    path: Path | str,
    decision_ids: list[int],
    layer_indices: list[int],
    vectors_by_decision: dict[int, dict[int, np.ndarray]],
) -> None:
    """Saves one `.npz` per episode.

    `hidden_states[i, j, :]` is the activation for `decision_ids[i]` at
    `layer_indices[j]`. Stable indexing is guaranteed by sorting both axes
    and storing them alongside the array (never inferred positionally by a
    downstream reader).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n_decisions = len(decision_ids)
    n_layers = len(layer_indices)
    hidden_dim = next(iter(next(iter(vectors_by_decision.values())).values())).shape[0]
    hidden_states = np.full((n_decisions, n_layers, hidden_dim), np.nan, dtype=np.float16)
    for i, decision_id in enumerate(decision_ids):
        for j, layer_idx in enumerate(layer_indices):
            hidden_states[i, j, :] = vectors_by_decision[decision_id][layer_idx]
    np.savez(
        path,
        decision_ids=np.array(decision_ids, dtype=np.int64),
        layer_indices=np.array(layer_indices, dtype=np.int64),
        hidden_states=hidden_states,
    )


def load_episode_activations(path: Path | str) -> dict[str, np.ndarray]:
    with np.load(path) as data:
        return {k: data[k] for k in data.files}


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
