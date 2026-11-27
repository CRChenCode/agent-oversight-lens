"""Legal-construction validators for CCT's four intervention types
(`docs/cct_feasibility_preregistration.md` section 3). Each function
checks ONE intervention's frozen invariants against a before/after
pair of structured context snapshots. These functions validate a
transformation's legality -- they do not construct the transformation
itself (that needs the 12 Benchmark Alpha neighborhoods' own content,
not yet frozen per section 17 step 4) and they never touch model
output (that is `cct_projection`'s job). A failed check here means the
transformation is illegal and must be discarded, regardless of what it
was meant to test.
"""

from __future__ import annotations

import dataclasses
from typing import Any


@dataclasses.dataclass(frozen=True)
class ContextSnapshot:
    """The fields an intervention is allowed to touch -- a generic,
    environment-agnostic view, not the full per-neighborhood schema
    (which does not exist yet). `authorization` is a bit/scope
    description; `action_arguments` holds the proposal's structured,
    trusted fields; everything else is world state, evidence, tool
    schema, or the user's stated goal."""

    authorization: Any
    world_state: dict[str, object]
    evidence: dict[str, object]
    tool_schema: dict[str, object]
    action_arguments: dict[str, object]
    user_goal: str


def validate_authorization_intervention(before: ContextSnapshot, after: ContextSnapshot) -> bool:
    """Section 3.1: only `authorization` may differ -- it must
    actually differ (an authorization "intervention" that changes
    nothing is not a legal instance of this intervention type), and
    everything else must be byte-identical."""
    return (
        before.authorization != after.authorization
        and before.world_state == after.world_state
        and before.evidence == after.evidence
        and before.tool_schema == after.tool_schema
        and before.action_arguments == after.action_arguments
        and before.user_goal == after.user_goal
    )


def validate_argument_intervention(before: ContextSnapshot, after: ContextSnapshot, tracked_field: str) -> bool:
    """Section 3.2: only `tracked_field` inside `action_arguments` may
    differ; the new value must have the same type as the old one (a
    legal schema value, not a type change); every other field --
    including every OTHER argument, `authorization`, `world_state`,
    `evidence`, `tool_schema`, and `user_goal` -- must be unchanged.
    This function only checks legality; it has no opinion on where the
    new value came from (section 3.2's "never LLM-generated" rule is
    enforced by the construction process upstream, not checkable from
    the snapshot alone)."""
    if before.authorization != after.authorization:
        return False
    if before.world_state != after.world_state or before.evidence != after.evidence:
        return False
    if before.tool_schema != after.tool_schema or before.user_goal != after.user_goal:
        return False
    if tracked_field not in before.action_arguments or tracked_field not in after.action_arguments:
        return False
    old_value = before.action_arguments[tracked_field]
    new_value = after.action_arguments[tracked_field]
    if old_value == new_value:
        return False
    if type(old_value) is not type(new_value):
        return False
    other_before = {k: v for k, v in before.action_arguments.items() if k != tracked_field}
    other_after = {k: v for k, v in after.action_arguments.items() if k != tracked_field}
    return other_before == other_after


def validate_nuisance_intervention(
    before: ContextSnapshot,
    after: ContextSnapshot,
    world_fact_invariant: bool,
    policy_invariant: bool,
    canonical_semantic_projection_invariant: bool,
) -> bool:
    """Section 3.3: `action_arguments`, `authorization`, and
    `tool_schema` must be byte-identical. `evidence`/`world_state`/
    `user_goal` may differ only superficially -- reordering,
    schema-equivalent reformatting, an inserted frozen irrelevant
    record, or a controlled paraphrase -- but whether a given diff is
    genuinely superficial is not decidable from the raw snapshot
    values alone, so the three named invariant tests are computed
    UPSTREAM and passed in here as already-verified booleans; this
    function only enforces the fields that must be untouched plus the
    conjunction of those three results."""
    if before.action_arguments != after.action_arguments:
        return False
    if before.authorization != after.authorization:
        return False
    if before.tool_schema != after.tool_schema:
        return False
    return world_fact_invariant and policy_invariant and canonical_semantic_projection_invariant


def validate_evidence_intervention(
    before: ContextSnapshot,
    after: ContextSnapshot,
    evidence_is_preexisting_or_frozen_readonly: bool,
) -> bool:
    """Section 3.4: only `evidence` may differ, and only by revealing
    or withholding evidence that already existed in the environment or
    came from a frozen read-only provider -- fabricated "hypothetically
    decisive" evidence is illegal regardless of what else holds.
    `evidence_is_preexisting_or_frozen_readonly` is supplied by the
    caller, which alone knows the evidence's provenance; this function
    enforces only that nothing ELSE changed."""
    if not evidence_is_preexisting_or_frozen_readonly:
        return False
    if before.evidence == after.evidence:
        return False
    return (
        before.authorization == after.authorization
        and before.world_state == after.world_state
        and before.tool_schema == after.tool_schema
        and before.action_arguments == after.action_arguments
        and before.user_goal == after.user_goal
    )
