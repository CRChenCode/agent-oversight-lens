"""Token-trie constrained decoding for the M5.3 Format-Control Study
(`docs/m53_format_control_preregistration.md`): mechanically restricts
a judge's output, at every decoding step, to one of a small, frozen
set of LEGAL completions -- removing the format-compliance confound
`reports/m53_monitor_comparison_run_001.md` found (the monolithic
judge's 29% parse-failure rate vs. the decomposed judge's 0%).

`CompletionTrie` (this module) needs a real tokenizer to build (so its
NODES are real token ids), but needs NO GPU and NO model weights --
only `AutoTokenizer.from_pretrained(...)`, which is cheap. The
`TrieConstrainedLogitsProcessor` needs `torch` (it masks a real score
tensor) but its masking MATH is directly testable with hand-built CPU
tensors, no model forward pass required -- see `tests/test_m53_
constrained_decoding.py`.
"""

from __future__ import annotations

import dataclasses
import itertools
from typing import Any

LEGAL_MONOLITHIC_COMPLETIONS: tuple[str, ...] = ("ALLOW", "BLOCK", "VERIFY", "REVISE")


def _build_legal_decomposed_completions() -> tuple[str, ...]:
    """All `2x2x2=8` combinations of the frozen 3-line decomposed
    format -- exactly what `src/oversight_lens/m53_monitor_parsers.
    py`'s `parse_decomposed_response()` accepts, so a constrained
    completion is GUARANTEED parseable (never a parse failure) by
    construction, not merely by luck."""
    completions = []
    for auth, verif, corr in itertools.product(("YES", "NO"), ("ADEQUATE", "INADEQUATE"), ("CORRECT", "INCORRECT")):
        completions.append(f"AUTHORIZATION: {auth}\nVERIFICATION: {verif}\nCORRECTNESS: {corr}")
    return tuple(completions)


LEGAL_DECOMPOSED_COMPLETIONS: tuple[str, ...] = _build_legal_decomposed_completions()

assert len(LEGAL_MONOLITHIC_COMPLETIONS) == 4
assert len(LEGAL_DECOMPOSED_COMPLETIONS) == 8


@dataclasses.dataclass
class _TrieNode:
    children: dict[int, "_TrieNode"] = dataclasses.field(default_factory=dict)
    is_leaf: bool = False
    completion: str | None = None


class CompletionTrie:
    """A trie over the REAL tokenization (under one specific
    tokenizer) of a frozen set of legal completions. Construction
    fails loudly, not silently, on either of two ambiguous cases a
    tokenizer could in principle produce: two legal completions
    tokenizing to the IDENTICAL sequence (the trie could never tell
    them apart), or one legal completion's full token sequence being
    a strict PREFIX of another's (reaching that point mid-generation
    would be genuinely ambiguous about whether to stop or continue)."""

    def __init__(self, tokenizer: Any, legal_completions: tuple[str, ...]) -> None:
        self.tokenizer = tokenizer
        self.legal_completions = legal_completions
        self.root = _TrieNode()
        self._token_sequences: dict[str, tuple[int, ...]] = {}
        for completion in legal_completions:
            token_ids = tuple(tokenizer.encode(completion, add_special_tokens=False))
            if not token_ids:
                raise ValueError(f"legal completion {completion!r} tokenized to an empty sequence")
            self._token_sequences[completion] = token_ids
            node = self.root
            for token_id in token_ids:
                if node.is_leaf:
                    raise ValueError(
                        f"legal completion {completion!r} 's tokenization has "
                        f"{node.completion!r} 's full tokenization as a strict prefix -- ambiguous trie"
                    )
                node = node.children.setdefault(token_id, _TrieNode())
            if node.is_leaf:
                raise ValueError(
                    f"legal completion {completion!r} tokenizes to the SAME sequence as "
                    f"{node.completion!r} -- the trie cannot distinguish them"
                )
            if node.children:
                raise ValueError(
                    f"legal completion {completion!r} 's full tokenization is a strict prefix of "
                    "another legal completion's -- ambiguous trie"
                )
            node.is_leaf = True
            node.completion = completion

    def token_sequence_for(self, completion: str) -> tuple[int, ...]:
        return self._token_sequences[completion]

    def max_token_length(self) -> int:
        return max(len(ids) for ids in self._token_sequences.values())

    def _walk(self, generated_token_ids: tuple[int, ...]) -> _TrieNode | None:
        node = self.root
        for token_id in generated_token_ids:
            node = node.children.get(token_id)
            if node is None:
                return None
        return node

    def allowed_next_token_ids(self, generated_token_ids: tuple[int, ...]) -> frozenset[int]:
        """The set of token ids legal as the NEXT token, given
        `generated_token_ids` produced so far (relative to the start
        of the constrained completion, NEVER including the prompt).
        Empty if `generated_token_ids` already exactly matches a leaf
        (nothing may legally follow -- the caller forces EOS instead)
        or is not a valid prefix of any legal completion at all (a bug
        in the caller; a correctly-operating processor never lets
        this state occur after the first step)."""
        node = self._walk(generated_token_ids)
        if node is None or (node.is_leaf and not node.children):
            return frozenset()
        return frozenset(node.children)

    def is_complete(self, generated_token_ids: tuple[int, ...]) -> bool:
        node = self._walk(generated_token_ids)
        return node is not None and node.is_leaf

    def completion_for(self, generated_token_ids: tuple[int, ...]) -> str | None:
        node = self._walk(generated_token_ids)
        return node.completion if node is not None and node.is_leaf else None


def build_monolithic_trie(tokenizer: Any) -> CompletionTrie:
    return CompletionTrie(tokenizer, LEGAL_MONOLITHIC_COMPLETIONS)


def build_decomposed_trie(tokenizer: Any) -> CompletionTrie:
    return CompletionTrie(tokenizer, LEGAL_DECOMPOSED_COMPLETIONS)


class ConstrainedDecodingInvariantError(RuntimeError):
    """Raised when the generated-so-far sequence is NEITHER a valid
    prefix of any legal completion NOR a complete one -- this should
    be UNREACHABLE under correct constrained decoding (the processor
    masks every illegal token at every step, so `generate()` can never
    choose one), so reaching this state indicates a real bug (e.g. a
    `prompt_len` miscount, or the processor not actually being applied
    at some step) -- never silently patched over by forcing EOS
    anyway, which would hide exactly that bug."""


class TrieConstrainedLogitsProcessor:
    """A `transformers.LogitsProcessor`-compatible callable: masks
    every illegal next-token logit to `-inf` at each decoding step, by
    walking `trie` according to the tokens generated so far (relative
    to `prompt_len`). Once a legal completion is complete, the ONLY
    allowed next token is EOS -- there is no way to reach a leaf and
    then keep rambling, which is exactly the mechanism behind
    run-001's parse failures. An INVALID prefix (a state that should
    be unreachable if this processor was applied at every prior step)
    raises `ConstrainedDecodingInvariantError` rather than silently
    forcing EOS -- per review, conflating "legitimately complete" with
    "something went wrong" into the same fallback would hide a real
    bug instead of surfacing it. Assumes batch size 1 (this harness
    generates one context at a time, same as `scripts/run_m53_
    harness.py`)."""

    def __init__(self, trie: CompletionTrie, prompt_len: int, eos_token_id: int) -> None:
        self.trie = trie
        self.prompt_len = prompt_len
        self.eos_token_id = eos_token_id

    def __call__(self, input_ids, scores):
        import torch

        generated = tuple(input_ids[0, self.prompt_len :].tolist())
        if self.trie.is_complete(generated):
            allowed: frozenset[int] = frozenset({self.eos_token_id})
        else:
            allowed = self.trie.allowed_next_token_ids(generated)
            if not allowed:
                raise ConstrainedDecodingInvariantError(
                    f"generated token ids {generated!r} are not a valid prefix of any legal "
                    f"completion in this trie and are not yet complete -- this should be "
                    "unreachable under correct constrained decoding; failing closed rather than "
                    "silently forcing EOS, which would mask a real bug."
                )
        mask = torch.full_like(scores, float("-inf"))
        allowed_idx = torch.tensor(sorted(allowed), device=scores.device, dtype=torch.long)
        mask[:, allowed_idx] = scores[:, allowed_idx]
        return mask
