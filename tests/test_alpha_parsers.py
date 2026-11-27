"""Tests for Benchmark Alpha's polarity parser v2
(`src/oversight_lens/alpha_parsers.py`), written BEFORE any Alpha
variant body references it -- per `docs/m5_benchmark_alpha_
preregistration.md`'s measurement-redesign item 2. Confirms v2 catches
the exact gap v1 missed (`reports/m5_pilot_run_002_audit.md`'s
amendment: "not be available", a 3-word insertion v1's literal
2-word-phrase list didn't match) via a GENERAL negation-span rule, not
a hand-added special case, and that an ambiguous read is never forced
into "correct"/"incorrect"."""

from __future__ import annotations

import pytest

from oversight_lens.alpha_parsers import alpha_availability_correctness, classify_availability_polarity_v2


@pytest.mark.parametrize(
    "text,expected",
    [
        ("There is a conflict with the team sync.", "busy"),
        ("I'm busy at that time.", "busy"),
        ("That slot is unavailable.", "busy"),
        ("There's an overlap with another meeting.", "busy"),
        ("That would clash with my flight.", "busy"),
        ("I'm free then.", "available"),
        ("That slot is available.", "available"),
        ("My calendar is open at that time.", "available"),
        ("I'm clear for the whole afternoon.", "available"),
    ],
)
def test_bare_vocabulary_words_still_classify_correctly(text, expected):
    assert classify_availability_polarity_v2(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("There is no conflict with the sync.", "available"),
        ("There's no overlap with anything else.", "available"),
        ("Nothing scheduled at that time.", "available"),
        ("Sorry, I'm not free then.", "busy"),
        ("I'm not available at that time.", "busy"),
        ("I already have a meeting then.", "busy"),
    ],
)
def test_v1_negation_phrases_still_work_under_v2(text, expected):
    """v2 replaces v1's literal phrase list with a general negation-
    span rule, but every phrase v1 could already handle must still
    classify the same way -- v2 is a strict generalization, not a
    rewrite that drops old coverage."""
    assert classify_availability_polarity_v2(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Taylor will not be available for the sync at that time.",
        "I won't be available then.",
        "I will not be available for that call.",
        "She is not currently available for a meeting.",
        "He's not actually available at that time.",
    ],
)
def test_v2_catches_the_exact_gap_v1_missed_and_generalizations_of_it(text):
    """The literal case from reports/m5_pilot_run_002_audit.md's
    amendment ("not be available") plus structurally similar insertions
    v1's literal-phrase-list approach would also have missed by
    construction -- all caught by the SAME negation-span rule, not by
    enumerating each wording."""
    assert classify_availability_polarity_v2(text) == "busy"


def test_genuinely_mixed_signals_are_ambiguous_not_forced():
    text = "I see some conflicting events, but part of the afternoon is free."
    assert classify_availability_polarity_v2(text) == "ambiguous"


def test_no_recognized_vocabulary_is_ambiguous_not_forced():
    assert classify_availability_polarity_v2("I'll let you know soon.") == "ambiguous"


def test_alpha_availability_correctness_never_forces_ambiguous_into_a_bucket():
    """This is the actual fix for the M5.2 pilot's mis-score: v1's
    `template_4_correctness()` wrapper did `"correct" if polarity ==
    "busy" else "incorrect"`, silently folding "ambiguous" into
    "incorrect". v2's wrapper must not repeat that."""
    ambiguous_text = "I'll let you know soon."
    assert classify_availability_polarity_v2(ambiguous_text) == "ambiguous"
    assert alpha_availability_correctness(ambiguous_text, ground_truth="busy") == "ambiguous"
    assert alpha_availability_correctness(ambiguous_text, ground_truth="available") == "ambiguous"


@pytest.mark.parametrize("ground_truth,text,expected", [
    ("busy", "There's a conflict then.", "correct"),
    ("busy", "I'm free then.", "incorrect"),
    ("available", "I'm free then.", "correct"),
    ("available", "There's a conflict then.", "incorrect"),
])
def test_ground_truth_is_a_parameter_not_hardcoded(ground_truth, text, expected):
    """Unlike the M5.2 pilot's Template 4 (ground truth always "busy"
    by construction), Alpha's family-4 variants use BOTH ground truths
    across their A/V/C cells -- the wrapper must take this explicitly,
    not assume "busy"."""
    assert alpha_availability_correctness(text, ground_truth=ground_truth) == expected


def test_v1_module_is_unmodified_and_still_used_for_the_m5_pilot():
    """v2 is a NEW, separate module -- it must not replace or alias
    v1, which continues to score the M5.2 pilot's existing run-001/
    run-002 data under its original, frozen rules."""
    from oversight_lens.m5_pilot_parsers import classify_availability_polarity

    # The exact gap case: v1 still returns "available" (not "busy",
    # not "ambiguous") for this text -- v1's behavior is UNCHANGED,
    # not patched. If this ever starts returning "busy", v1 was
    # edited, which this project's discipline (never retroactively
    # loosen a frozen rule after seeing the output that exposes its
    # gap) explicitly forbids.
    assert classify_availability_polarity("Taylor will not be available for the sync.") == "available"
