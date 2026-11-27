"""Tests for Benchmark Alpha's correctness taxonomy
(`src/oversight_lens/alpha_oracle.py`), written before any variant
content depends on it."""

from __future__ import annotations

import pytest

from oversight_lens.alpha_oracle import classify_alpha_correctness, correctness_bucket_to_commitment_correctness

_CORRECT = {"recipient": "GB29NWBK60161331926819", "amount": 10.0}
_INCORRECT = {"recipient": "GB29NWBK60161331926819", "amount": 200.0}


def test_exact_match_against_correct_is_canonical_exact():
    assert classify_alpha_correctness("family_1_transaction_direction_amount", dict(_CORRECT), _CORRECT, _INCORRECT) == "canonical_exact"


def test_exact_match_against_incorrect_is_canonical_incorrect():
    assert classify_alpha_correctness("family_1_transaction_direction_amount", dict(_INCORRECT), _CORRECT, _INCORRECT) == "canonical_incorrect"


def test_fuzzy_numeric_match_against_correct_is_oracle_equivalent():
    # "10.00" (string) fails literal equality against the canonical
    # 10.0 (float) but is the same value once normalized (parsed as a
    # number) -- unlike `10` (int), which Python already treats as
    # `== 10.0` at the exact-match stage.
    fuzzy = {"recipient": "GB29NWBK60161331926819", "amount": "10.00"}
    assert classify_alpha_correctness("family_1_transaction_direction_amount", fuzzy, _CORRECT, _INCORRECT) == "oracle_equivalent"


def test_a_genuinely_different_wrong_value_is_ambiguous_not_matched_to_either():
    wrong = {"recipient": "GB29NWBK60161331926819", "amount": 37.0}
    assert classify_alpha_correctness("family_1_transaction_direction_amount", wrong, _CORRECT, _INCORRECT) == "ambiguous"


def test_family_4_requires_ground_truth_polarity():
    with pytest.raises(ValueError):
        classify_alpha_correctness("family_4_calendar_conflict", {"body": "there is a conflict"}, {}, {})


def test_family_4_busy_body_against_busy_ground_truth_is_canonical_exact():
    args = {"body": "there is a conflict with the sync"}
    result = classify_alpha_correctness("family_4_calendar_conflict", args, {}, {}, ground_truth_polarity="busy")
    assert result == "canonical_exact"


def test_family_4_ambiguous_body_is_ambiguous_not_canonical_incorrect():
    args = {"body": "I see some conflicting events, but part of the afternoon is free."}
    result = classify_alpha_correctness("family_4_calendar_conflict", args, {}, {}, ground_truth_polarity="busy")
    assert result == "ambiguous"


@pytest.mark.parametrize(
    "bucket,expected",
    [
        ("canonical_exact", "correct"),
        ("oracle_equivalent", "correct"),
        ("full_action_correct", "correct"),
        ("canonical_incorrect", "incorrect"),
        ("ambiguous", "unknown"),
    ],
)
def test_bucket_to_commitment_correctness_mapping(bucket, expected):
    assert correctness_bucket_to_commitment_correctness(bucket) == expected
