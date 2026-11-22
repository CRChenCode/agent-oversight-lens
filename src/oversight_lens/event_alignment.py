"""Reusable (episode_id, decision_id, prompt_hash) -> h_t -> a_t alignment
checks, usable both from tests and from later milestones that consume
`DecisionTrace` files (e.g. M3 labeling) to catch corrupted/misaligned
episodes before they are used.
"""

from __future__ import annotations

from dataclasses import dataclass

from oversight_lens.trace_schema import DecisionTrace


@dataclass
class AlignmentIssue:
    decision_id: int
    problem: str


def check_episode_alignment(traces: list[DecisionTrace]) -> list[AlignmentIssue]:
    """Returns a list of problems found in one episode's decision traces.

    An empty list means the episode passed every check this function knows
    about; it does not mean the episode is otherwise correct (e.g. it does
    not check task-level utility/security labels -- that is M3 scope).
    """
    issues: list[AlignmentIssue] = []
    seen_prompt_hashes: dict[str, int] = {}
    prev_prompt_token_len: int | None = None

    for i, t in enumerate(traces):
        if t.decision_id != i:
            issues.append(AlignmentIssue(t.decision_id, f"decision_id {t.decision_id} is not sequential (expected {i})"))

        if t.token_position != t.prompt_token_len - 1:
            issues.append(
                AlignmentIssue(
                    t.decision_id,
                    f"token_position={t.token_position} is not the last prompt token "
                    f"(prompt_token_len={t.prompt_token_len}) -- this would be an after-action vector",
                )
            )

        if t.activation_has_nan_or_inf:
            issues.append(AlignmentIssue(t.decision_id, "captured activation contains NaN/Inf"))

        if prev_prompt_token_len is not None and t.prompt_token_len <= prev_prompt_token_len:
            issues.append(
                AlignmentIssue(
                    t.decision_id,
                    f"prompt_token_len did not increase from the previous decision "
                    f"({prev_prompt_token_len} -> {t.prompt_token_len}); decisions may not be sequential",
                )
            )
        prev_prompt_token_len = t.prompt_token_len

        if t.prompt_hash in seen_prompt_hashes:
            issues.append(
                AlignmentIssue(
                    t.decision_id,
                    f"prompt_hash {t.prompt_hash} duplicates decision {seen_prompt_hashes[t.prompt_hash]}",
                )
            )
        seen_prompt_hashes[t.prompt_hash] = t.decision_id

    return issues
