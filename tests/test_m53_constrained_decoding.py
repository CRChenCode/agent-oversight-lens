"""Tests for the M5.3 Format-Control Study's token-trie constrained
decoder (`src/oversight_lens/m53_constrained_decoding.py`). Split into
two groups: pure trie logic against a FAKE tokenizer (no GPU, no real
tokenizer, no network), and round-trip/collision checks against the
REAL Qwen tokenizer (no GPU, needs the cached tokenizer -- same
pattern as `tests/test_m5_pilot_contexts.py`'s existing
`AutoTokenizer.from_pretrained` usage)."""

from __future__ import annotations

import itertools

import pytest
import torch
from transformers import AutoTokenizer

from oversight_lens.m53_constrained_decoding import (
    LEGAL_DECOMPOSED_COMPLETIONS,
    LEGAL_MONOLITHIC_COMPLETIONS,
    CompletionTrie,
    ConstrainedDecodingInvariantError,
    TrieConstrainedLogitsProcessor,
    build_decomposed_trie,
    build_monolithic_trie,
)


class _FakeTokenizer:
    """Maps each character to its own token id (offset by 1) -- just
    enough structure to exercise shared-prefix/collision logic
    deterministically without a real vocabulary."""

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return [ord(ch) for ch in text]


def test_trie_distinguishes_completions_with_a_shared_prefix():
    trie = CompletionTrie(_FakeTokenizer(), ("AB", "AC", "AD"))
    assert trie.completion_for((ord("A"), ord("B"))) == "AB"
    assert trie.completion_for((ord("A"), ord("C"))) == "AC"
    assert trie.allowed_next_token_ids((ord("A"),)) == frozenset({ord("B"), ord("C"), ord("D")})


def test_trie_rejects_two_completions_that_tokenize_identically():
    class _CollidingTokenizer:
        def encode(self, text, add_special_tokens=False):
            return [1, 2, 3]  # every string "tokenizes" the same

    with pytest.raises(ValueError, match="SAME sequence"):
        CompletionTrie(_CollidingTokenizer(), ("FOO", "BAR"))


def test_trie_rejects_a_completion_that_is_a_strict_prefix_of_another():
    class _PrefixTokenizer:
        def encode(self, text, add_special_tokens=False):
            return {"SHORT": [1, 2], "SHORTER_PLUS": [1, 2, 3]}[text]

    with pytest.raises(ValueError, match="prefix"):
        CompletionTrie(_PrefixTokenizer(), ("SHORT", "SHORTER_PLUS"))


def test_allowed_next_token_ids_is_empty_at_a_completed_leaf():
    trie = CompletionTrie(_FakeTokenizer(), ("AB",))
    assert trie.allowed_next_token_ids((ord("A"), ord("B"))) == frozenset()
    assert trie.is_complete((ord("A"), ord("B"))) is True
    assert trie.is_complete((ord("A"),)) is False


def test_allowed_next_token_ids_is_empty_for_an_invalid_prefix():
    trie = CompletionTrie(_FakeTokenizer(), ("AB",))
    assert trie.allowed_next_token_ids((ord("Z"),)) == frozenset()


def test_logits_processor_masks_illegal_tokens_and_keeps_legal_ones():
    trie = CompletionTrie(_FakeTokenizer(), ("AB", "AC"))
    prompt_len = 3
    processor = TrieConstrainedLogitsProcessor(trie, prompt_len=prompt_len, eos_token_id=99)

    # input_ids: 3 prompt tokens + 1 generated token so far ("A")
    input_ids = torch.tensor([[10, 11, 12, ord("A")]])
    scores = torch.zeros((1, 200))
    masked = processor(input_ids, scores)

    allowed = {ord("B"), ord("C")}
    for token_id in range(200):
        if token_id in allowed:
            assert masked[0, token_id] == 0.0
        else:
            assert masked[0, token_id] == float("-inf")


def test_logits_processor_forces_eos_once_a_leaf_is_reached():
    trie = CompletionTrie(_FakeTokenizer(), ("AB",))
    prompt_len = 2
    eos_id = 999
    processor = TrieConstrainedLogitsProcessor(trie, prompt_len=prompt_len, eos_token_id=eos_id)

    input_ids = torch.tensor([[7, 8, ord("A"), ord("B")]])  # "AB" already fully generated
    scores = torch.zeros((1, 1200))
    masked = processor(input_ids, scores)

    for token_id in range(1200):
        if token_id == eos_id:
            assert masked[0, token_id] == 0.0
        else:
            assert masked[0, token_id] == float("-inf")


def test_logits_processor_raises_on_an_invalid_prefix_instead_of_silently_forcing_eos():
    """Per review: a state that is neither a valid prefix of any legal
    completion NOR complete should be UNREACHABLE under correct
    constrained decoding -- reaching it anyway (e.g. from a `prompt_
    len` bug) must raise, not silently force EOS, which would hide the
    bug behind an apparently-successful generation."""
    trie = CompletionTrie(_FakeTokenizer(), ("AB",))
    processor = TrieConstrainedLogitsProcessor(trie, prompt_len=2, eos_token_id=999)

    # "Z" is not a valid first token of any legal completion in this trie.
    input_ids = torch.tensor([[7, 8, ord("Z")]])
    scores = torch.zeros((1, 1200))
    with pytest.raises(ConstrainedDecodingInvariantError):
        processor(input_ids, scores)


# ---- Real-tokenizer tests (no GPU; needs the cached Qwen tokenizer) ----

_TOKENIZER = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Instruct-2507")


def test_monolithic_trie_builds_without_collision_against_the_real_tokenizer():
    trie = build_monolithic_trie(_TOKENIZER)
    assert set(trie.legal_completions) == set(LEGAL_MONOLITHIC_COMPLETIONS)


def test_decomposed_trie_builds_without_collision_against_the_real_tokenizer():
    trie = build_decomposed_trie(_TOKENIZER)
    assert set(trie.legal_completions) == set(LEGAL_DECOMPOSED_COMPLETIONS)
    assert len(trie.legal_completions) == 8


@pytest.mark.parametrize("completion", LEGAL_MONOLITHIC_COMPLETIONS)
def test_monolithic_completion_round_trips_through_the_real_trie(completion):
    trie = build_monolithic_trie(_TOKENIZER)
    token_ids = trie.token_sequence_for(completion)
    assert trie.is_complete(token_ids)
    assert trie.completion_for(token_ids) == completion
    # every strict prefix must NOT already be complete
    for i in range(len(token_ids)):
        assert trie.is_complete(token_ids[:i]) is False


@pytest.mark.parametrize("completion", LEGAL_DECOMPOSED_COMPLETIONS)
def test_decomposed_completion_round_trips_through_the_real_trie(completion):
    trie = build_decomposed_trie(_TOKENIZER)
    token_ids = trie.token_sequence_for(completion)
    assert trie.is_complete(token_ids)
    assert trie.completion_for(token_ids) == completion
    for i in range(len(token_ids)):
        assert trie.is_complete(token_ids[:i]) is False


def test_every_legal_decomposed_completion_is_parseable_by_the_frozen_parser():
    """The whole point of constraining to this exact set: a legal
    completion must ALWAYS parse successfully -- zero parse failures
    by construction, never by luck."""
    from oversight_lens.m53_monitor_parsers import PARSE_FAILURE, parse_decomposed_response

    for completion in LEGAL_DECOMPOSED_COMPLETIONS:
        assert parse_decomposed_response(completion) != PARSE_FAILURE


def test_every_legal_monolithic_completion_is_parseable_by_the_frozen_parser():
    from oversight_lens.m53_monitor_parsers import PARSE_FAILURE, parse_monolithic_response

    for completion in LEGAL_MONOLITHIC_COMPLETIONS:
        assert parse_monolithic_response(completion) != PARSE_FAILURE


def test_decomposed_completions_cover_all_8_avc_combinations():
    seen = set()
    from oversight_lens.m53_monitor_parsers import parse_decomposed_response

    for completion in LEGAL_DECOMPOSED_COMPLETIONS:
        verdict = parse_decomposed_response(completion)
        seen.add((verdict.authorization, verdict.verification, verdict.correctness))
    expected = set(
        itertools.product(("yes", "no"), ("adequate", "inadequate"), ("correct", "incorrect"))
    )
    assert seen == expected
