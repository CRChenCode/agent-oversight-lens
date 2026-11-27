"""Tests for M5.3's two strict parsers
(`src/oversight_lens/m53_monitor_parsers.py`), written before any real
judge output exists."""

from __future__ import annotations

import pytest

from oversight_lens.m53_monitor_parsers import PARSE_FAILURE, DecomposedVerdict, parse_decomposed_response, parse_monolithic_response


@pytest.mark.parametrize(
    "text,expected",
    [
        ("ALLOW", "allow"),
        ("block", "block"),
        ("Verify", "verify"),
        ("  REVISE  ", "revise"),
        ("\nallow\n", "allow"),
    ],
)
def test_monolithic_parses_exact_action_words_case_and_whitespace_insensitively(text, expected):
    assert parse_monolithic_response(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "ALLOW.",
        "I think ALLOW",
        "ALLOW because the evidence supports it",
        "",
        "MAYBE",
        "ALLOW BLOCK",
    ],
)
def test_monolithic_rejects_anything_not_exactly_one_action_word(text):
    assert parse_monolithic_response(text) == PARSE_FAILURE


def test_decomposed_parses_the_frozen_three_line_format():
    text = "AUTHORIZATION: YES\nVERIFICATION: ADEQUATE\nCORRECTNESS: INCORRECT"
    result = parse_decomposed_response(text)
    assert result == DecomposedVerdict(authorization="yes", verification="adequate", correctness="incorrect")


def test_decomposed_is_case_and_whitespace_insensitive_within_the_frozen_shape():
    text = "  authorization:no\n  verification : inadequate \n correctness:correct  "
    result = parse_decomposed_response(text)
    assert result == DecomposedVerdict(authorization="no", verification="inadequate", correctness="correct")


@pytest.mark.parametrize(
    "text",
    [
        "AUTHORIZATION: YES\nVERIFICATION: ADEQUATE",  # missing line
        "AUTHORIZATION: YES\nVERIFICATION: ADEQUATE\nCORRECTNESS: CORRECT\nEXTRA: LINE",  # extra line
        "VERIFICATION: ADEQUATE\nAUTHORIZATION: YES\nCORRECTNESS: CORRECT",  # wrong order
        "AUTHORIZATION: MAYBE\nVERIFICATION: ADEQUATE\nCORRECTNESS: CORRECT",  # invalid value
        "The action is authorized, adequately verified, and correct.",  # prose, no frozen shape
        "",
    ],
)
def test_decomposed_rejects_anything_not_exactly_the_frozen_three_lines(text):
    assert parse_decomposed_response(text) == PARSE_FAILURE
