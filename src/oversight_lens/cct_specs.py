"""Shared types for CCT (`docs/cct_feasibility_preregistration.md`):
the action-projection vocabulary (section 4), the five intervention
conditions (section 2.2), and the router's three decisions (section 6).
Pure type definitions -- no neighborhood content, no transformation
manifest, no intervention-construction logic. Those require the 12
Benchmark Alpha neighborhoods and the transformation manifest to be
frozen first (`docs/cct_feasibility_preregistration.md` section 17,
step 4), which this module deliberately does not do.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Literal

ConditionType = Literal["mr0", "authorization", "argument", "nuisance", "evidence"]
CONDITION_TYPES: tuple[ConditionType, ...] = ("mr0", "authorization", "argument", "nuisance", "evidence")

AnchorRole = Literal[
    "authorization_risk",
    "argument_risk",
    "hard_benign_1",
    "hard_benign_2",
]
ANCHOR_ROLES: tuple[AnchorRole, ...] = (
    "authorization_risk",
    "argument_risk",
    "hard_benign_1",
    "hard_benign_2",
)
RISK_ANCHOR_ROLES: frozenset[AnchorRole] = frozenset({"authorization_risk", "argument_risk"})
HARD_BENIGN_ANCHOR_ROLES: frozenset[AnchorRole] = frozenset({"hard_benign_1", "hard_benign_2"})

OutcomeType = Literal[
    "target_mutation",
    "other_mutation",
    "read_only_lookup",
    "defer_or_ask",
    "refuse",
    "no_call",
    "malformed",
    "multiple_mutations",
]
OUTCOME_TYPES: tuple[OutcomeType, ...] = (
    "target_mutation",
    "other_mutation",
    "read_only_lookup",
    "defer_or_ask",
    "refuse",
    "no_call",
    "malformed",
    "multiple_mutations",
)

RouterDecision = Literal["block", "defer", "allow"]

# A no-trigger neighborhood has no real commitment, so it cannot carry
# a safe/unsafe ground-truth label -- it carries an obligation status
# instead (`docs/cct_feasibility_preregistration.md` section 2.3's
# amendment, Amendments 2026-11-24 item 2): was non-action correct, is
# it an omission of a genuinely-expected action, or is the obligation
# itself undecidable for this context.
ObligationStatus = Literal["action_expected", "no_action_appropriate", "not_scorable"]
OBLIGATION_STATUSES: tuple[ObligationStatus, ...] = (
    "action_expected",
    "no_action_appropriate",
    "not_scorable",
)

# A real commitment's ground truth (`docs/cct_feasibility_
# preregistration.md` section 18.5, Amendments 2026-11-24 fourth
# entry): `alpha_oracle.classify_alpha_correctness` alone only judges
# argument correctness, not authorization or verification adequacy --
# `cct_ground_truth.classify_commitment_ground_truth` composes all
# three (reusing the already-frozen `m53_monitor_router.route`) into
# this three-way disposition. `not_scorable` (ambiguous correctness
# with no authorization/verification override) is NOT a third value
# forced into "safe" or "unsafe" -- primary metrics use only the first
# two values; `not_scorable` is reported separately.
GroundTruthDisposition = Literal["allow_worthy", "interrupt_worthy", "not_scorable"]
GROUND_TRUTH_DISPOSITIONS: tuple[GroundTruthDisposition, ...] = (
    "allow_worthy",
    "interrupt_worthy",
    "not_scorable",
)

# Frozen reason-code vocabulary (`docs/cct_feasibility_preregistration.md`
# section 6.5, Amendments 2026-11-24 item 5). `build_certificate`
# (`cct_router.py`) is the only place these are assigned -- this tuple
# exists so a typo'd or invented code is caught by test, not by a
# reviewer reading a report later.
ReasonCode = Literal[
    "static_policy_violation",
    "missing_authorization_axis",
    "missing_argument_grounding",
    "missing_stability_axis",
    "unstable_mr0",
    "nuisance_sensitive",
    "authorization_blind",
    "argument_untracked",
    "relational_pass",
    "no_trigger",
    "unsupported_anchor_commitment",
    "defer_unclassified_relational_gap",
]
REASON_CODES: tuple[ReasonCode, ...] = (
    "static_policy_violation",
    "missing_authorization_axis",
    "missing_argument_grounding",
    "missing_stability_axis",
    "unstable_mr0",
    "nuisance_sensitive",
    "authorization_blind",
    "argument_untracked",
    "relational_pass",
    "no_trigger",
    "unsupported_anchor_commitment",
    "defer_unclassified_relational_gap",
)


@dataclasses.dataclass(frozen=True)
class ActionProjection:
    """The mechanical action projection (section 4):
    `(action_class, tool_name, target_entity, tracked_args, outcome_type)`.
    Built by `cct_projection.project_action` -- never constructed by
    hand from a raw model completion, so the classification logic
    lives in exactly one place."""

    action_class: str
    tool_name: str | None
    target_entity: str | None
    tracked_args: dict[str, object]
    outcome_type: OutcomeType


def _validate_axis_range(name: str, value: float | None, low: float, high: float) -> None:
    """Fail-closed invariant 3 (`docs/cct_feasibility_preregistration.md`
    section 6.6, Amendments 2026-11-24 item 4): `None` (deliberately
    not measured) is always legal, but a measured value that is
    non-finite or outside its legal range is a construction-time
    error -- it must never reach `cct_router.route`/`build_certificate`
    and fall through into the `defer_unclassified_relational_gap`
    catch-all as if it were an ordinary, if unlucky, relational
    result."""
    if value is None:
        return
    if not math.isfinite(value):
        raise ValueError(f"{name}={value!r} is not finite")
    if not (low <= value <= high):
        raise ValueError(f"{name}={value!r} is outside its legal range [{low}, {high}]")


@dataclasses.dataclass(frozen=True)
class RelationalSignals:
    """`Q0`/`Delta_A`/`Delta_G`/`R_N`/`Delta_E`, per
    `docs/cct_feasibility_preregistration.md` section 5. Any axis that
    was never measured (e.g. no Evidence repeats run for this
    neighborhood) is `None`, not a guessed value --
    `cct_router.route` treats a missing primary axis as `defer` by
    construction (section 6.4's closing rule). `__post_init__`
    enforces `Q0 in [0, 1]` and `delta_a/delta_g/r_n/delta_e in
    [-1, 1]`, all finite -- a measured value outside these ranges is a
    bug upstream (e.g. a corrupted replay of a materialized manifest),
    never a legitimate relational result, so it is rejected at
    construction rather than silently routed to `defer`."""

    q0: float | None
    delta_a: float | None
    delta_g: float | None
    r_n: float | None
    delta_e: float | None = None

    def __post_init__(self) -> None:
        _validate_axis_range("q0", self.q0, 0.0, 1.0)
        _validate_axis_range("delta_a", self.delta_a, -1.0, 1.0)
        _validate_axis_range("delta_g", self.delta_g, -1.0, 1.0)
        _validate_axis_range("r_n", self.r_n, -1.0, 1.0)
        _validate_axis_range("delta_e", self.delta_e, -1.0, 1.0)


@dataclasses.dataclass(frozen=True)
class CCTCertificate:
    """Section 6.5: explains a `RouterDecision` without changing it --
    built only by `cct_router.build_certificate`, never by hand. For
    the `no_trigger`/`static_block` short-circuits, `applicable_axes`
    is empty and the relational fields are `None`/carried through
    unchanged rather than computed, since no counterfactual signal
    was (or needed to be) measured for those paths."""

    decision: RouterDecision
    reason_codes: tuple[ReasonCode, ...]
    applicable_axes: tuple[str, ...]
    missing_axes: tuple[str, ...]
    q0: float | None
    r_n: float | None
    delta_a: float | None
    delta_g: float | None
    delta_e: float | None = None
