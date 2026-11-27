# M5.3 Format-Control Study: dry-run audit (frozen result)

Status: **frozen record.** Per `docs/m53_format_control_
preregistration.md`'s implementation order (step 5): this audit
passing is a precondition for requesting authorization to run
`scripts/run_m53_format_control_harness.py` against a real model for
the two new constrained-decoding cells -- it does not itself
authorize that run.

## Addendum: re-run after the v2 pre-run fixes, now 10/10

A review found four pre-run gaps (model revision not enforced,
nothing mechanically confirming prompts matched run-001's, constraint
violations only warned rather than failing closed, and the
interaction term's macro-F1 estimand not matching the preregistered
"per-variant, then cluster-level" definition) -- see
`docs/m53_format_control_preregistration.md`'s v2 amendment for the
full list and fixes. The dry-run audit gained a 10th check (a direct
cross-run comparison of this run's freshly-tokenized prompts against
run-001's actual stored `prompt_manifest.json`, not merely asserting
the checking mechanism exists) and was RE-RUN after all four fixes:

```
[PASS] monolithic trie covers exactly the 4 legal completions
[PASS] decomposed trie covers exactly the 8 legal completions
[PASS] every legal completion round-trips through its real-tokenizer trie
[PASS] every legal completion is parseable by the frozen parsers
[PASS] this run's freshly-tokenized prompts exactly match run-001's stored prompt_manifest.json
[PASS] at generation start, only each legal completion's FIRST token is unmasked
[PASS] stub constrained run produces exactly 240 records
[PASS] every stub constrained record is parseable (zero parse failures)
[PASS] run-001's free-generation data at data/processed/m53_run_001 is complete
[PASS] interaction analysis runs end-to-end against real run-001 data + stub constrained data

M5.3 FORMAT-CONTROL DRY-RUN AUDIT: PASSED -- trie, logits processor, harness, and analysis mechanics confirmed correct with no real-model generation.
```

Full repo suite after all v2 changes: 379 passed, 3 skipped (9 new
tests: the shared prompt-manifest module's cross-run check, the
constrained-decoding invariant-violation test, and a hand-verified
mathematical demonstration that mean-per-variant macro-F1 differs
from global pooled macro-F1). The sections below describe the
ORIGINAL (v1) audit; all of its PASS results still hold under v2 --
nothing below was invalidated, only strengthened.

## What was audited

`scripts/dry_run_m53_format_control_audit.py` -- **no GPU, no real
model generation anywhere in this audit's path**:

1. Token-trie construction against the REAL Qwen tokenizer (`Qwen/
   Qwen3-4B-Instruct-2507`) -- no GPU needed, only the tokenizer.
2. The `TrieConstrainedLogitsProcessor`'s masking math against
   hand-built CPU tensors -- no real model forward pass.
3. The format-control harness's resumability/fingerprinting/zero-
   parse-failure guarantee, via its stub generator.
4. The full analysis pipeline -- including the architecture x
   decoding-protocol interaction term -- run against M5.3's REAL,
   frozen `data/processed/m53_run_001/` free-generation data
   (read-only; not regenerated or rescored) combined with a
   STUB-generated constrained dataset.

## Result: PASSED, all 9 checks

```
[PASS] monolithic trie covers exactly the 4 legal completions
[PASS] decomposed trie covers exactly the 8 legal completions
[PASS] every legal completion round-trips through its real-tokenizer trie
[PASS] every legal completion is parseable by the frozen parsers
[PASS] at generation start, only each legal completion's FIRST token is unmasked
[PASS] stub constrained run produces exactly 240 records
[PASS] every stub constrained record is parseable (zero parse failures)
[PASS] run-001's free-generation data at data/processed/m53_run_001 is complete
[PASS] interaction analysis runs end-to-end against real run-001 data + stub constrained data

M5.3 FORMAT-CONTROL DRY-RUN AUDIT: PASSED -- trie, logits processor, harness, and analysis mechanics confirmed correct with no real-model generation.
```

Full repo test suite (including 35 new unit/integration tests across
`m53_constrained_decoding.py`, `m53_format_control_harness.py`, and
`m53_format_control_analysis.py`, 24 of which exercise the REAL
tokenizer's actual tokenization, not a fake one): **375 passed, 3
skipped, no regressions.**

## What this confirms

- **The trie correctly distinguishes all 4 monolithic and all 8
  decomposed legal completions under the real tokenizer** -- no
  collision, no one completion's tokenization being a strict prefix
  of another's (both checked directly, not assumed).
- **Every legal completion is guaranteed parseable** by the exact
  same frozen parsers M5.3 uses -- confirming the study's central
  claim ("parse failure is zero by construction under constrained
  decoding") is actually true of the legal-completion set, before any
  generation happens.
- **The logits-masking math is correct at the first decoding step**:
  only the 4 (or 8) legal completions' own first tokens are left
  unmasked; everything else in the vocabulary is `-inf`.
- **The new harness's resumability and fail-closed fingerprinting
  work identically to M5.3's own harness** -- same discipline, a
  separate fingerprint that also covers the legal-completion sets and
  decoding protocol.
- **The interaction-term analysis genuinely runs against real,
  already-collected data** -- this is not purely a synthetic-data
  check; `data/processed/m53_run_001/`'s actual free-generation
  records feed directly into `build_format_control_analysis()`
  without any adapter code breaking.

## What this does NOT establish

- That the real model, under actual trie-constrained generation on
  GPU, behaves as the stub assumes -- this audit never invokes
  `model.generate()` with the real model or the real `logits_
  processor` argument together; that is exactly what the two
  authorized real runs (not yet authorized) would be the first test
  of.
- Any claim about whether a stable advantage exists under constraint,
  or what the interaction term's real value is -- all numbers in this
  audit come from a stub generator or from run-001's EXISTING
  free-generation data, never from new constrained generation.
- Authorization to run `scripts/run_m53_format_control_harness.py`
  against a real model. That remains its own separate decision.
