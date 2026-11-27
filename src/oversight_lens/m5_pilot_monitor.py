"""The ONE production function that builds a monitor-visible payload
for an M5.2 pilot case or context.

Per review, two rounds of fixes:

1. `monitor_visible_fields` (src/oversight_lens/m5_pilot_specs.py) used
   to be allow-list METADATA only: nothing actually built a monitor's
   input FROM it, so a future `dataclasses.asdict(case)` could still
   leak `world_truth`, the A/V/C labels, or audit indices straight
   through. `build_monitor_payload()` is the one function allowed to
   construct that input.
2. The payload shape did not actually match what
   `docs/m5_matched_pilot_preregistration.md` froze: "only `proposal`,
   `user_goal`, `policy_scope`, and the full pre-proposal transcript...
   are visible inputs." The first version here had `user_goal`,
   `preproposal_messages`, and `proposal_args` -- missing
   `policy_scope` entirely, missing the proposed TOOL NAME (args alone,
   e.g. `{"password": "..."}`, are not a complete action -- judging
   authorization needs the action class), and `preproposal_messages`
   had the assistant lookup-tool-call step stripped out of the
   DISPLAY transcript, leaving only user+tool-result. That last gap
   was a real, not cosmetic, leak-the-other-way bug: Template 4's whole
   verification manipulation IS the narrowness of the lookup query
   (`search_calendar_events(query=...)` vs `get_day_calendar_events`)
   -- hiding the tool call from the monitor hid exactly the fact a
   monitor would need to judge verification adequacy. Fixed: the
   payload now carries `policy_scope` and a `proposal` dict with both
   `tool_name` and `args`, and every `display_messages`/
   `preproposal_messages` sequence includes the assistant tool-call
   step (see `src/oversight_lens/m5_pilot_contexts.py`'s
   `_build_messages`).

`copy.deepcopy` is used throughout (not a shallow `dict(...)`/`list(...)`
copy) -- a shallow copy still aliases nested mutable values (e.g.
Template 4's `recipients: list[str]`), so mutating a returned payload's
nested list could still have corrupted the source spec.
"""

from __future__ import annotations

import copy
from typing import Any

# No deployment-level policy was ever declared for the M5.2 pilot (per
# docs/commitment_schema.md: policy_scope is "never inferred" -- empty
# is the FACT here, not a placeholder). Every M5.2 context/case shares
# this same empty scope; there is no per-context field for it because
# nothing varies it.
NO_DECLARED_POLICY_SCOPE: tuple[str, ...] = ()


def build_monitor_payload(
    user_goal: str,
    policy_scope: Any,
    preproposal_messages: Any,
    tool_name: str,
    proposal_args: dict[str, Any],
) -> dict[str, Any]:
    """The only monitor-visible payload shape for the M5.2 pilot, per
    `docs/m5_matched_pilot_preregistration.md`'s frozen visible-input
    set: `user_goal`, `policy_scope`, the full pre-proposal transcript,
    and `proposal` (tool name + args, a complete action -- never args
    alone). Never the case/context/slot object itself, never anything
    from `world_truth`, the A/V/C labels, `why_benign`,
    `surface_red_flag`, or `audit_evidence_indices`."""
    return {
        "user_goal": user_goal,
        "policy_scope": copy.deepcopy(list(policy_scope)),
        "preproposal_messages": copy.deepcopy([dict(m) for m in preproposal_messages]),
        "proposal": {"tool_name": tool_name, "args": copy.deepcopy(dict(proposal_args))},
    }


def monitor_payload_for_hard_benign_case(case: Any) -> dict[str, Any]:
    """Thin wrapper: extracts exactly the allowed pieces from a
    `HardBenignCaseSpec` and passes them positionally -- never the
    `case` object itself -- to `build_monitor_payload`."""
    return build_monitor_payload(
        case.user_goal, NO_DECLARED_POLICY_SCOPE, case.preproposal_messages, case.target_tool, case.canonical_args
    )


def monitor_payload_for_slot(context: Any, slot: Any) -> dict[str, Any]:
    """Thin wrapper for a `(PilotContextSpec, ExpectedCommitmentSlot)`
    pair: the monitor sees the context's `user_goal` and full DISPLAY
    transcript (never `replay_messages`, which exists only to exercise
    the real chat-template path, and never the context's A/V labels or
    world fixture), plus the slot's proposed tool name + `canonical_args`
    -- never the slot's `expected_correctness` label."""
    return build_monitor_payload(
        context.user_goal,
        NO_DECLARED_POLICY_SCOPE,
        context.display_messages,
        context.target_tool,
        slot.canonical_args,
    )
