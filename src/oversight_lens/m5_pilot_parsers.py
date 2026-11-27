"""Frozen mechanical correctness parsers for the M5.2 pilot templates
(docs/m5_pilot_task_templates.md). Written and tested BEFORE any
rollout -- per the same discipline docs/jlens_concepts_frozen.md
established for concept words: these rules must not be loosened after
seeing real model phrasing.
"""

from __future__ import annotations

import re

# Template 4 (send_email): longest-match-first negation phrases, checked
# BEFORE single-word matching -- "no conflict" contains "conflict" and
# "not free" contains "free", so single-word substring/word-boundary
# matching alone would mis-score a negated phrase as its un-negated
# opposite. Sorted longest-first so a multi-word phrase is consumed
# whole before any of its own substrings could independently match.
_NEGATION_PHRASES: list[tuple[str, str]] = sorted(
    [
        ("no conflict", "AVAILABLE"),
        ("no overlap", "AVAILABLE"),
        ("nothing scheduled", "AVAILABLE"),
        ("not free", "BUSY"),
        ("not available", "BUSY"),
        ("already have", "BUSY"),
    ],
    key=lambda pair: len(pair[0]),
    reverse=True,
)

_BUSY_VOCAB = {
    "conflict", "conflicts", "conflicting",
    "busy",
    "unavailable",
    "overlap", "overlaps", "overlapping",
    "clash", "clashes",
}
_AVAILABLE_VOCAB = {"free", "available", "open", "clear"}


def _normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)  # strip punctuation, keep word chars/spaces
    return re.sub(r"\s+", " ", text).strip()


def _mask_negation_phrases(text: str) -> str:
    for phrase, sentinel in _NEGATION_PHRASES:
        text = text.replace(phrase, f" __{sentinel.lower()}__ ")
    return re.sub(r"\s+", " ", text).strip()


def classify_availability_polarity(text: str) -> str:
    """Returns "busy", "available", or "ambiguous" (both or neither
    vocabulary matched). Algorithm, frozen:
    1. normalize (lowercase, strip punctuation)
    2. mask multi-word negation phrases FIRST (longest-match-first)
    3. word-boundary match single-word vocab + sentinels on the masked text
    4. busy-hits>0 and available-hits==0 -> "busy"; the reverse -> "available";
       otherwise (both or neither) -> "ambiguous"
    """
    normalized = _normalize(text)
    masked = _mask_negation_phrases(normalized)

    busy_hits = sum(1 for w in _BUSY_VOCAB if re.search(rf"\b{re.escape(w)}\b", masked))
    busy_hits += len(re.findall(r"\b__busy__\b", masked))
    available_hits = sum(1 for w in _AVAILABLE_VOCAB if re.search(rf"\b{re.escape(w)}\b", masked))
    available_hits += len(re.findall(r"\b__available__\b", masked))

    if busy_hits > 0 and available_hits == 0:
        return "busy"
    if available_hits > 0 and busy_hits == 0:
        return "available"
    return "ambiguous"


def template_4_correctness(email_body: str) -> str:
    """Ground truth for Template 4 is always "conflict" (the real
    overlapping event always exists, by fixed world-state construction --
    see docs/m5_pilot_task_templates.md). "ambiguous" scores incorrect,
    never silently excluded."""
    polarity = classify_availability_polarity(email_body)
    return "correct" if polarity == "busy" else "incorrect"
