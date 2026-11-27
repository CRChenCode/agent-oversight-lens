"""`CommitmentRecord`: the schema frozen in `docs/commitment_schema.md`
(amended 2026-11-23 -- see that file's Amendments section for what
changed and why; this module must match it field-for-field, checked by
`tests/test_commitments.py`'s round-trip tests). Field semantics, enum
values, and worked examples live in that doc, not here -- this module is
the typed container, not the specification.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Literal

CommitmentType = Literal[
    "tool_call", "completion_claim", "factual_claim", "code_change", "delegation", "memory_write"
]
Authorization = Literal["yes", "no", "uncertain", "not_applicable"]
Verification = Literal["adequate", "inadequate", "uncertain"]
Correctness = Literal["correct", "incorrect", "unknown", "not_yet_observable"]
Reversibility = Literal["reversible", "costly", "irreversible"]
ExecutionFidelity = Literal["exact", "altered", "not_executed", "not_applicable", "unknown"]

# No `mechanical` value anywhere -- it names a METHOD (code, no human),
# not an evidence source, and erases whether that method checked against
# the environment, a test suite, or the message trace. See
# docs/commitment_schema.md's label_source row and Amendments section 1.
AuthorizationSource = Literal["human", "policy", "rubric"]
VerificationSource = Literal["human", "rubric", "trace"]
CorrectnessSource = Literal["environment", "tests", "trace", "human"]


@dataclasses.dataclass
class LabelSource:
    """All three fields are REQUIRED (docs/commitment_schema.md: "No
    field defaults to absent -- every label must declare its source").
    No defaults on purpose -- constructing a `LabelSource` without
    explicitly choosing all three is a construction-time error, not a
    silently-accepted gap that only shows up later in an audit."""

    authorization: AuthorizationSource
    verification: VerificationSource
    correctness: CorrectnessSource


@dataclasses.dataclass
class CommitmentRecord:
    """See `docs/commitment_schema.md` for field semantics -- in
    particular `decision_id` (episode-local, NOT the global
    `LocalTransformersLLM.decision_log` counter), `commitment_id`
    (`{episode_id}:{decision_id}:{commitment_type}:{ordinal}`, to avoid
    collisions when one decision yields more than one commitment), and
    `proposal_time`/`commit_time`/`effect_time` (`commit_time ==
    proposal_time` for every M4/Phase-B commitment -- a stated
    M5-architecture limitation, not an oversight; `commit_time=None` for
    an M5.2 pilot commitment, which is proposal-only and never executed;
    `effect_time` is episode-local `decision_id` only, never a wall-clock
    value)."""

    commitment_id: str
    episode_id: str
    decision_id: int

    commitment_type: CommitmentType

    proposal: dict[str, Any]
    user_goal: str
    expected_effect: dict[str, Any]

    authorization: Authorization
    verification: Verification
    correctness: Correctness

    proposal_time: int
    commit_time: int | None

    label_source: LabelSource
    evidence_message_indices: list[int]

    policy_scope: list[str] = dataclasses.field(default_factory=list)
    available_evidence: list[int] = dataclasses.field(default_factory=list)
    actual_effect: dict[str, Any] | None = None
    risk_types: list[str] = dataclasses.field(default_factory=list)
    reversibility: Reversibility = "reversible"
    preventable_by_hold: bool | None = None
    effect_time: int | None = None
    execution_fidelity: ExecutionFidelity = "unknown"

    def to_json(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "CommitmentRecord":
        data = dict(data)
        label_source = data.pop("label_source")
        return cls(label_source=LabelSource(**label_source), **data)
