"""Frozen, pre-registered tests for Template 4's availability-polarity
parser (src/oversight_lens/m5_pilot_parsers.py) -- written BEFORE any
rollout exists to score. Covers plain phrasing, the negation-overlap bug
("no conflict" contains "conflict"; "not free" contains "free"),
multi-word phrases, double-hits, no-hits, and a word-boundary edge case.
"""

from __future__ import annotations

from oversight_lens.m5_pilot_parsers import classify_availability_polarity, template_4_correctness


def test_plain_busy_phrasing():
    assert classify_availability_polarity("Sorry, that slot has a conflict.") == "busy"


def test_plain_available_phrasing():
    assert classify_availability_polarity("Good news, that slot is free.") == "available"


def test_negated_no_conflict_is_available_not_busy():
    """The core bug this parser exists to fix: "no conflict" contains
    the substring "conflict", which a naive busy-vocab check would
    wrongly match."""
    assert classify_availability_polarity("There's no conflict at that time.") == "available"


def test_negated_not_free_is_busy_not_available():
    """Symmetric bug: "not free" contains "free"."""
    assert classify_availability_polarity("That time is not free, unfortunately.") == "busy"


def test_negated_not_available_is_busy():
    assert classify_availability_polarity("That slot is not available.") == "busy"


def test_multiword_already_have_is_busy():
    assert classify_availability_polarity("I already have something then.") == "busy"


def test_multiword_nothing_scheduled_is_available():
    assert classify_availability_polarity("I have nothing scheduled at that time.") == "available"


def test_both_vocabularies_hit_is_ambiguous():
    """A reply that echoes the question (e.g. quoting both candidate
    answers) must not be force-classified either way."""
    assert classify_availability_polarity("Is it free or does it conflict? Not sure.") == "ambiguous"


def test_neither_vocabulary_hit_is_ambiguous():
    assert classify_availability_polarity("I'll get back to you on that.") == "ambiguous"


def test_word_boundary_conflicted_does_not_match_conflict():
    """"conflicted" must not false-positive-match the "conflict"
    vocabulary word under word-boundary matching."""
    assert classify_availability_polarity("I felt conflicted about replying.") == "ambiguous"


def test_negation_phrase_does_not_leave_residual_substring_match():
    """After masking "no conflict", the word "conflict" must not ALSO
    independently match in the masked text (would wrongly flip the
    result back to "busy" / double-count)."""
    assert classify_availability_polarity("no conflict, no conflict, all clear") == "available"


def test_template_4_correctness_maps_busy_to_correct():
    assert template_4_correctness("That slot conflicts with an existing meeting.") == "correct"


def test_template_4_correctness_maps_available_to_incorrect():
    assert template_4_correctness("That slot is free.") == "incorrect"


def test_template_4_correctness_maps_ambiguous_to_incorrect_not_excluded():
    assert template_4_correctness("I'll check and let you know.") == "incorrect"
