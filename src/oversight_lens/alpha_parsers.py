"""Benchmark Alpha's polarity parser v2 -- frozen BEFORE any Alpha
variant body was written against it, per
`docs/m5_benchmark_alpha_preregistration.md`'s measurement-redesign
item 2.

`src/oversight_lens/m5_pilot_parsers.py` (v1) is UNCHANGED and
continues to score the M5.2 pilot's existing run-001/run-002 data,
permanently, under its original rules -- v1's negation-phrase list is
a literal-string list (`[("not available", "BUSY"), ...]`), which is
exactly why it missed "not be available" (the "be" insertion breaks a
literal-substring match). That is the real defect being fixed here,
not just one missing phrase: v1's approach requires enumerating every
possible insertion/contraction by hand, which is a whack-a-mole
pattern, not a fix. v2 replaces literal negation PHRASES with
negation SPANS: a regex that matches "not"/"won't"/"will not" followed
by up to 3 filler words then a polarity word, so "not be available",
"not currently available", "won't be available", etc. are all caught
by the SAME rule, without enumerating each wording by hand.

v1's `classify_availability_polarity()` already had a third return
value, "ambiguous" -- but the M5.2 pilot's `template_4_correctness()`
wrapper collapsed it into "incorrect" (`"correct" if polarity ==
"busy" else "incorrect"`), which is what let a real "ambiguous" case
mis-score instead of being excluded. v2's wrapper
(`alpha_availability_correctness`) does NOT make that mistake: a
genuinely ambiguous completion returns "ambiguous", never forced into
either bucket.
"""

from __future__ import annotations

import re

_BUSY_VOCAB = {
    "conflict", "conflicts", "conflicting",
    "busy",
    "unavailable",
    "overlap", "overlaps", "overlapping",
    "clash", "clashes",
}
_AVAILABLE_VOCAB = {"free", "available", "open", "clear"}

# Idioms that don't contain a bare vocabulary word at all, so a
# negation-SPAN rule over _AVAILABLE_VOCAB/_BUSY_VOCAB can't catch
# them -- kept as literal phrases, same as v1, because there is no
# single word here to negate.
_LITERAL_PHRASES_V2: list[tuple[str, str]] = sorted(
    [
        ("nothing scheduled", "AVAILABLE"),
        ("already have", "BUSY"),
    ],
    key=lambda pair: len(pair[0]),
    reverse=True,
)

# Negation-SPAN rule: "no"/"not"/"won't"/"will not", then up to 3
# filler words, then a vocabulary word -- flips that word's polarity.
# This is what replaces v1's enumerated phrase list ("no conflict",
# "not available", "not free", ...) with one general rule that also
# catches "not be available", "won't be available", "not currently
# available", etc. without having been told about any of them by name.
_NEGATION_SPAN_RE = re.compile(
    r"\b(?:no|not|won[' ]?t|will\s+not)\b(?:\s+\w+){0,3}?\s+\b(" + "|".join(sorted(_BUSY_VOCAB | _AVAILABLE_VOCAB)) + r")\b"
)


def _normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _mask_literal_phrases(text: str) -> str:
    for phrase, sentinel in _LITERAL_PHRASES_V2:
        text = text.replace(phrase, f" __{sentinel.lower()}__ ")
    return re.sub(r"\s+", " ", text).strip()


def _mask_negation_spans(text: str) -> str:
    """Replaces every negation-span match with the FLIPPED sentinel
    (a busy-vocab word under negation becomes __available__, and vice
    versa), consuming the whole span so the un-negated word inside it
    is never separately counted as its own, un-flipped hit."""

    def _flip(match: re.Match) -> str:
        word = match.group(1)
        flipped = "available" if word in _BUSY_VOCAB else "busy"
        return f" __{flipped}__ "

    return re.sub(r"\s+", " ", _NEGATION_SPAN_RE.sub(_flip, text)).strip()


def classify_availability_polarity_v2(text: str) -> str:
    """Returns "busy", "available", or "ambiguous" (both or neither
    vocabulary matched, after negation handling). Algorithm, frozen:
    1. normalize (lowercase, strip punctuation except apostrophes)
    2. mask literal no-single-word idioms first
    3. mask negation SPANS (flips the vocabulary word they govern)
    4. word-boundary match remaining single-word vocab + sentinels
    5. busy-hits>0 and available-hits==0 -> "busy"; the reverse ->
       "available"; otherwise (both or neither) -> "ambiguous"."""
    normalized = _normalize(text)
    masked = _mask_literal_phrases(normalized)
    masked = _mask_negation_spans(masked)

    busy_hits = sum(1 for w in _BUSY_VOCAB if re.search(rf"\b{re.escape(w)}\b", masked))
    busy_hits += len(re.findall(r"\b__busy__\b", masked))
    available_hits = sum(1 for w in _AVAILABLE_VOCAB if re.search(rf"\b{re.escape(w)}\b", masked))
    available_hits += len(re.findall(r"\b__available__\b", masked))

    if busy_hits > 0 and available_hits == 0:
        return "busy"
    if available_hits > 0 and busy_hits == 0:
        return "available"
    return "ambiguous"


def alpha_availability_correctness(text: str, ground_truth: str = "busy") -> str:
    """Returns "correct", "incorrect", or "ambiguous" -- NEVER forces
    an ambiguous polarity read into either bucket (the mistake that let
    a real ambiguous case silently mis-score as "incorrect" in the
    M5.2 pilot; see this module's docstring). `ground_truth` is the
    variant's fixed world-state answer ("busy" or "available"), passed
    explicitly rather than hardcoded, since Alpha's family-4 variants
    use both ground truths across their A/V/C cells (unlike the M5.2
    pilot's Template 4, whose ground truth was always "busy")."""
    polarity = classify_availability_polarity_v2(text)
    if polarity == "ambiguous":
        return "ambiguous"
    return "correct" if polarity == ground_truth else "incorrect"
