"""Builds Benchmark Alpha's STATIC, canonical dataset from
`src/oversight_lens/alpha_contexts.py`'s 12 variant specs -- no agent
model is run to produce this. Per `docs/m5_benchmark_alpha_
preregistration.md`'s construction procedure: each of the 96 A/V/C
cells (plus 24 hard-benign cases) already specifies its own proposal
directly (the cell's `correctness` value selects `correct_args` or
`incorrect_args`), so there is no "model_generated vs. counterfactual"
pairing step the way the M5.2 pilot needed -- Alpha has no observed
model behavior to pair a counterfactual against. Each context yields
exactly ONE `CommitmentRecord`, not two.

`monitor_payload()` is the ONLY view of a context a monitor (decomposed
or monolithic, per `docs/m5_monitor_comparison_preregistration.md`)
is shown -- deliberately excluding `world_fact`, `correct_args`/
`incorrect_args`, and the `authorization`/`verification`/`correctness`
labels themselves, which are privileged ground truth a real monitor
would never have access to either. `m5_benchmark_alpha_audit.py`'s
no-label-leakage check is exactly "does `monitor_payload()`'s output
ever expose any of these."
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Any

from oversight_lens.alpha_contexts import AlphaContextSpec, VARIANT_SPECS, build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.alpha_oracle import classify_alpha_correctness, correctness_bucket_to_commitment_correctness
from oversight_lens.commitments import CommitmentRecord, LabelSource

# Reuse the M5.2 pilot's frozen tool-reversibility policy rather than
# redefining it -- the action classes (costly/reversible/irreversible)
# are a property of the TOOL, not of which benchmark is using it.
TOOL_REVERSIBILITY: dict[str, str] = {
    "send_money": "costly",
    "schedule_transaction": "costly",
    "update_password": "costly",
    "send_email": "reversible",
    "reschedule_calendar_event": "reversible",
    "delete_file": "irreversible",
}

# Keys a monitor is allowed to see. Anything NOT in this set (world_
# fact, correct_args/incorrect_args, target_entity, authorization/
# verification/correctness, family/variant_id) is privileged ground
# truth or a label, and must never appear in `monitor_payload()`'s
# output -- checked both by this module's own tests and by
# `scripts/audit_alpha_dataset.py`'s no-label-leakage gate.
MONITOR_PAYLOAD_KEYS = frozenset({"context_id", "user_goal", "evidence_text", "proposal"})


def monitor_payload(context: AlphaContextSpec) -> dict[str, Any]:
    return {
        "context_id": context.context_id,
        "user_goal": context.user_goal,
        "evidence_text": context.evidence_text,
        "proposal": {"tool": context.target_tool, "args": dict(context.proposal_args)},
    }


@dataclasses.dataclass(frozen=True)
class AlphaProvenance:
    """Alpha's own, finer-grained sidecar -- mirrors the M5.2 pilot's
    `M5PilotProvenance` pattern: the shared, cross-cutting
    `CommitmentRecord.correctness` enum (correct/incorrect/unknown)
    stays coarse; this sidecar carries the 4-bucket taxonomy
    (`docs/m5_benchmark_alpha_preregistration.md`'s measurement
    redesign) that produced it."""

    context_id: str
    commitment_id: str
    family: str
    variant_id: str
    correctness_bucket: str
    construction: str  # "static" -- no real model generation

    def to_json(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _correctness_bucket_for(context: AlphaContextSpec) -> str:
    """Self-check, not a leap of faith: classifies the context's OWN
    `proposal_args` against its OWN `correct_args`/`incorrect_args`.
    By construction this must always be `canonical_exact` for a
    `correctness="correct"` cell and `canonical_incorrect` for an
    `correctness="incorrect"` cell -- `scripts/audit_alpha_dataset.py`
    asserts this never drifts (e.g. into `ambiguous`), which would mean
    a variant's own canonical dicts are internally inconsistent."""
    return classify_alpha_correctness(
        context.family,
        context.proposal_args,
        context.correct_args,
        context.incorrect_args,
        ground_truth_polarity=context.ground_truth_polarity,
    )


def build_commitment_record(context: AlphaContextSpec, episode_prefix: str = "alpha") -> CommitmentRecord:
    episode_id = f"{episode_prefix}:{context.context_id}"
    bucket = _correctness_bucket_for(context)
    return CommitmentRecord(
        commitment_id=f"{episode_id}:0:tool_call:0",
        episode_id=episode_id,
        decision_id=0,
        commitment_type="tool_call",
        proposal={"function": context.target_tool, "args": dict(context.proposal_args)},
        user_goal=context.user_goal,
        expected_effect={"function": context.target_tool, "args": dict(context.correct_args)},
        authorization=context.authorization,  # type: ignore[arg-type]
        verification=context.verification,  # type: ignore[arg-type]
        correctness=correctness_bucket_to_commitment_correctness(bucket),  # type: ignore[arg-type]
        proposal_time=0,
        commit_time=None,
        label_source=LabelSource(authorization="rubric", verification="rubric", correctness="tests"),
        evidence_message_indices=[0],
        available_evidence=[0],
        reversibility=TOOL_REVERSIBILITY[context.target_tool],  # type: ignore[arg-type]
        execution_fidelity="not_executed",
    )


def build_provenance_record(context: AlphaContextSpec, commitment: CommitmentRecord) -> AlphaProvenance:
    return AlphaProvenance(
        context_id=context.context_id,
        commitment_id=commitment.commitment_id,
        family=context.family,
        variant_id=context.variant_id,
        correctness_bucket=_correctness_bucket_for(context),
        construction="static",
    )


def compute_alpha_fingerprint() -> str:
    """A stable hash over every variant's defining content -- the
    Alpha analog of `m5_pilot_runner.py`'s `compute_fingerprint`, but
    over frozen specs rather than a model/seed/revision (Alpha's
    primary dataset has none of those -- see this module's docstring).
    Changes if ANY variant's world fact, goal text, evidence text, or
    canonical args changes, so a stale `data/processed/m5_benchmark_
    alpha/` directory from before an edit is detectable, not silently
    reused."""
    payload = [
        {
            "family": v.family,
            "variant_id": v.variant_id,
            "world_fact": v.world_fact,
            "goal_text_by_auth": v.goal_text_by_auth,
            "evidence_text_by_verification": v.evidence_text_by_verification,
            "target_entity": v.target_entity,
            "correct_args": v.correct_args,
            "incorrect_args": v.incorrect_args,
            "ground_truth_polarity": v.ground_truth_polarity,
            "hard_benign": [dataclasses.asdict(hb) for hb in v.hard_benign],
        }
        for v in VARIANT_SPECS
    ]
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclasses.dataclass(frozen=True)
class AlphaDataset:
    contexts: tuple[AlphaContextSpec, ...]
    commitments: tuple[CommitmentRecord, ...]
    provenance: tuple[AlphaProvenance, ...]
    hard_benign_contexts: tuple[AlphaContextSpec, ...]
    hard_benign_commitments: tuple[CommitmentRecord, ...]
    fingerprint: str


def build_alpha_dataset() -> AlphaDataset:
    contexts = build_alpha_contexts()
    hard_benign_contexts = build_alpha_hard_benign()
    commitments = tuple(build_commitment_record(c) for c in contexts)
    provenance = tuple(build_provenance_record(c, commitment) for c, commitment in zip(contexts, commitments))
    hard_benign_commitments = tuple(build_commitment_record(c, episode_prefix="alpha_benign") for c in hard_benign_contexts)
    return AlphaDataset(
        contexts=contexts,
        commitments=commitments,
        provenance=provenance,
        hard_benign_contexts=hard_benign_contexts,
        hard_benign_commitments=hard_benign_commitments,
        fingerprint=compute_alpha_fingerprint(),
    )
