# M5.3 Format-Control Study: reasoning architecture x decoding protocol (preregistration, v2)

Status: **COMPLETE.** Design frozen before any infrastructure was
built; infrastructure built and dry-run-verified (10/10 checks,
`reports/m53_format_control_dry_run_audit.md`); the two real
constrained-decoding runs were then authorized and executed (SLURM
job `2041911`, 240/240 generations, zero constraint violations).
**Result: the free-generation architecture gap does NOT persist under
constrained decoding, and the interaction is statistically
significant (permutation p=0.0039 accuracy, p=0.0049 macro-F1) --**
full record: `reports/m53_format_control_run_001.md`. Per this
document's own decision structure (step 6, below), this is a negative
finding for a standalone decomposed-architecture advantage, so no
Benchmark Beta variants are warranted by this result. This document
fixed the study's design, metrics, and interpretation rules BEFORE any
of that -- same discipline as every other frozen-before-rollout
document in this project. It is a SEPARATE study from M5.3 proper
(`docs/m5_monitor_comparison_preregistration.md`), motivated by
`reports/m53_monitor_comparison_run_001.md`'s finding that the
monolithic judge's 29% parse-failure rate (vs. the decomposed judge's
0%) is a plausible confound for that run's (already non-significant)
point-estimate gap. **M5.3 itself is closed; run-001 is its final
result and is not reopened, rerun, or rescored by anything here.**

## Amendment (v2): four pre-run gaps found and fixed; a causal-wording tightening

A review of the built-but-not-yet-run infrastructure found four
problems -- two implementation gaps, two that would have affected
causal interpretation -- all fixed before this study's dry-run audit
was re-run (and before requesting authorization for real inference):

1. **Model revision was not actually enforced to match run-001's.**
   The runner re-resolved "the current remote revision" by default,
   without checking it equalled run-001's frozen SHA. Fixed: `scripts/
   run_m53_format_control_harness.py` now defines `PRIMARY_MODEL_
   REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"` (run-001's
   exact SHA) as a frozen constant, requests exactly that revision for
   the primary run, and verifies the resolved revision equals it
   before proceeding -- any other revision requires `--exploratory`.
2. **Nothing mechanically confirmed the constrained run's tokenized
   prompts actually matched run-001's.** "Only the decoding protocol
   changed" was code intent, not a verified experimental fact. Fixed:
   the runner now requires `--free-results-dir`, and BEFORE any
   generation (a) loads every one of run-001's 240 records and
   confirms model name/revision/seed match exactly, (b) builds this
   run's own tokenized prompt-hash manifest and confirms it is
   byte-for-byte identical to run-001's stored `prompt_manifest.json`
   (`src/oversight_lens/m53_prompt_manifest.py`, now shared between
   both M5.3 scripts rather than duplicated), and (c) writes/checks a
   NEW `trie_token_manifest.json` freezing the legal completions'
   actual tokenizer ENCODING (not just the completion strings, which
   were already in the fingerprint). The dry-run audit now verifies
   (a)/(b) for real, against run-001's actual stored manifest, not
   merely asserting the mechanism exists.
3. **A constraint violation was a warning, not a failure.** If
   generation somehow didn't land on a legal completion, the old code
   printed a warning and still persisted a fallback-decoded record --
   directly contradicting "parse failure is zero by construction."
   Fixed in two layers: `TrieConstrainedLogitsProcessor` now raises
   `ConstrainedDecodingInvariantError` the moment it finds an invalid
   (non-prefix, non-complete) generated sequence, instead of silently
   forcing EOS; and the runner's `generate_one` now raises (aborting
   the whole run, persisting nothing for that attempt) if `trie.
   completion_for(...)` ever returns `None` after generation, as
   defense in depth.
4. **The interaction term's macro-F1 point estimate used the wrong
   estimand.** The preregistered design (below) specifies "per-variant
   metric, then cluster-level estimand" -- but the code's PRIMARY
   point estimate was computed from a global pooled macro-F1 over all
   96 cells directly, while only the SIGNIFICANCE TEST used the 12
   per-variant differences. Global pooled macro-F1 and mean-per-
   variant macro-F1 are not equal (F1 is nonlinear). Fixed:
   `InteractionResult`'s primary fields (`free_gap`/`constrained_gap`/
   `interaction`) now always use the mean of the 12 per-variant
   values; the global pooled computation is kept as separate,
   explicitly-labeled `global_*` fields, descriptive only, never fed
   into the significance test or presented as the headline number.

Also, per explicit instruction, causal language is tightened
throughout the Interpretation rules (below): constrained decoding
removes BOTH format non-compliance AND the ability to produce visible
reasoning text -- a disappearing gap is evidence the gap does not
persist under this forced-choice protocol, not standalone proof it
was "caused by format compliance." A non-significant gap-
disappearance must be phrased as "consistent with," never "driven by"
or "explained by."

**None of this touches Benchmark Alpha, the legal-completion sets, or
the primary 2x2 structure** -- all four fixes are to the harness's own
engineering/statistical machinery and this document's wording.

## Motivation

Run-001 could not separate two different explanations for its
observed gap:
1. The decomposed judge reasons better (an architecture effect).
2. The decomposed judge's 3-line structured format is easier for this
   model to produce exactly, so fewer of its real judgments are lost
   to parse failure (a format/decoding-protocol effect).

Run-001's own design cannot distinguish these, because "architecture"
and "output-format difficulty" were confounded in both of its cells:
the monolithic judge used free generation into a hard one-word
constraint; the decomposed judge used free generation into an easier
3-line constraint. This study removes that confound by holding
"architecture" and "decoding protocol" as two INDEPENDENT factors.

## Design: a 2x2 of architecture x decoding protocol

|  | Free generation | Constrained decoding |
|---|---|---|
| **Monolithic (direct)** | run-001 (frozen, reused, NOT rerun) | NEW run |
| **A/V/C decomposed** | run-001 (frozen, reused, NOT rerun) | NEW run |

- **Free-generation cells**: exactly `reports/m53_monitor_comparison_
  run_001.md`'s existing data (`data/processed/m53_run_001/`),
  unmodified. No new generation, no rescoring, no label change of any
  kind.
- **Constrained-decoding cells**: TWO new real-model runs (monolithic-
  constrained, decomposed-constrained), where the model's output is
  mechanically restricted, at every decoding step, to one of a small,
  frozen set of LEGAL completions:
  - Monolithic: exactly one of `{ALLOW, BLOCK, VERIFY, REVISE}` (4
    legal completions).
  - Decomposed: exactly one of the 8 legal 3-line completions --
    `AUTHORIZATION: {YES|NO}\nVERIFICATION: {ADEQUATE|INADEQUATE}\n
    CORRECTNESS: {CORRECT|INCORRECT}`, all `2x2x2=8` combinations.
  - Enforced via TOKEN-TRIE-constrained decoding: a trie built from
    each legal completion's REAL tokenization (under the exact model
    revision used throughout this project), walked step-by-step during
    `generate()` via a custom `LogitsProcessor` that masks every
    illegal next-token logit to `-inf`, so the model is PHYSICALLY
    unable to produce anything outside the legal set. Once a
    completion is fully produced, the processor forces EOS -- there is
    no way to "almost" produce a legal completion and then continue
    rambling, which is exactly the mechanism behind run-001's parse
    failures.
  - Everything else held IDENTICAL to run-001's free-generation cells:
    same model (`Qwen/Qwen3-4B-Instruct-2507`), same resolved revision,
    same 96 controlled + 24 hard-benign contexts, same frozen
    `render_messages()` prompts (system + user, unchanged wording --
    this study holds the SEMANTIC prompt fixed and varies only whether
    output legality is mechanically enforced), same greedy decoding,
    same `seed=1234`, same one-call-per-judge-per-context structure.
  - **Parse failures are zero by construction** on the constrained
    cells -- there is no illegal token sequence the model can produce,
    so `resolve_verdict()`'s parse-failure branch is unreachable for
    these two cells (checked directly: see "Dry-run gate," below).

## Primary research question

**Once output legality is mechanically enforced (removing the format-
compliance confound), does the decomposed judge still show an
advantage over the monolithic judge?**

## Primary metrics (unchanged from M5.3, reused as-is)

- Accuracy on the 96 controlled cells.
- Mean-per-variant macro-F1 (the SAME cluster-level estimand
  `check_stable_advantage()` already uses -- not a global pooled
  value; see `docs/m5_monitor_comparison_preregistration.md`'s v4
  amendment).
- The exact variant-level sign-flip permutation test, over the 12
  variants, as the SOLE primary significance test (sign test and
  cluster bootstrap remain sensitivity-only, same as M5.3).
- The 24 hard-benign cases' false-interruption rate, reported
  SEPARATELY, same discipline as M5.3 -- never pooled into the
  controlled-cell metrics.

All of the above are computed WITHIN the constrained condition
(decomposed-constrained vs. monolithic-constrained) using the exact
same frozen functions in `src/oversight_lens/m53_monitor_metrics.py`
-- no new metric code for this comparison, only new DATA to feed it.

## The key new metric: the architecture-by-protocol interaction

For each of accuracy and macro-F1 (computed per-variant, then the
cluster-level estimand per protocol):

```
interaction = (Decomposed - Monolithic)_constrained - (Decomposed - Monolithic)_free
```

This directly measures how much of run-001's free-generation
architecture gap survives once the format-compliance confound is
removed. Computed per-variant (12 values) so the SAME cluster-aware
significance machinery (permutation test over the 12 per-variant
interaction values) can test whether the interaction itself is
distinguishable from zero -- not just eyeballed from two point
estimates.

## Interpretation rules (frozen BEFORE seeing any constrained-decoding output)

**A causal-wording constraint that applies to ALL four rules below**:
constrained decoding does not isolate "format compliance" as a single
clean variable. It mechanically removes TWO things at once: (a) the
ability to violate the output-format instruction, and (b) the ability
to produce any free-form reasoning text before committing to an
answer. A gap that disappears under constraint is therefore evidence
that **the free-generation gap does not persist under this forced-
choice protocol** -- it is NOT, by itself, proof that the gap was
"caused by format compliance" specifically, since suppressing visible
reasoning is a bundled part of the same intervention and was never
isolated from it. Correct phrasing:
- A NON-SIGNIFICANT gap-disappearance may be described as "**consistent
  with** run-001's gap being driven substantially by format
  compliance" -- never as "substantially driven by" or "explained by"
  stated as settled fact.
- Only a gap-disappearance for which the interaction term's OWN
  permutation test is significant supports the stronger, protocol-
  dependence claim ("the gap depends on the decoding protocol") --
  and even then, "format compliance specifically" vs. "suppressed
  reasoning specifically" remain confounded with each other inside
  this one study; distinguishing those two would require a THIRD
  condition (e.g. constrained decoding that still permits a short
  reasoning span before the forced answer), not attempted here.

With that constraint in place:

- **Gap disappears or reverses under constraint, interaction
  significant**: supports "the free-generation gap does not persist
  under forced-choice decoding" -- report as protocol-dependent, with
  the causal-wording constraint above (not attributed to format
  compliance alone). Do not search for a different metric that
  revives an architecture claim.
- **Gap disappears or reverses under constraint, interaction NOT
  significant**: report as "consistent with" format/reasoning-
  suppression explaining the original gap -- NOT as a settled
  explanation. The weaker phrasing is required here specifically.
- **Gap persists as a STABLE advantage under constraint** (passes the
  full three-part `check_stable_advantage()` criterion within the
  constrained condition): cleaner evidence for a genuine architecture
  effect, with the format-compliance confound removed (though the
  reasoning-suppression confound is still bundled in, per above) --
  but still a SINGLE study on Benchmark Alpha's 12 variants. Per the
  user's own instruction, this must still be confirmed on NEW
  Benchmark Beta variants (independent replication) before being
  treated as established; it does not, by itself, authorize M5.4.
- **Gap persists as a large point estimate but does NOT pass the
  stable-advantage bar under constraint** (e.g. magnitude clears 10pp
  but direction-consistency or significance still fails): the effect
  may be real but is highly task-dependent -- informative, but
  explicitly NOT sufficient to proceed toward M5.4.
- **Both conditions improve substantially under constraint, but the
  GAP between them stays roughly the same size** (interaction term
  near zero and not significant): constraining output format/
  suppressing reasoning helps absolute performance for both judges,
  but does not explain the architecture gap one way or the other --
  report both facts separately, don't conflate "constraint helps" with
  "constraint explains the gap."

## Frozen configuration (concrete, not abstract)

- **Model**: `Qwen/Qwen3-4B-Instruct-2507`, same resolved revision as
  run-001 (`cdbee75f17c01a7cc42f958dc650907174af0554`) -- re-resolved
  via the same mechanism at run time and checked to match; a silently
  different revision between this study and run-001 would itself be a
  confound.
- **Prompts**: identical `render_messages()` output as run-001 (same
  system + user text, same `monitor_payload()` fields) -- this study
  varies ONLY the decoding protocol, never the semantic prompt.
- **Decoding**: greedy (`do_sample=False`), `seed=1234`,
  `max_new_tokens` set generously enough to cover the LONGEST legal
  completion (the 3-line decomposed format) with headroom -- a
  constrained sequence can never exceed its own legal completion's
  length, so this is not a tunable "advantage" for either judge, only
  a ceiling that's never actually reached.
- **Context set**: the SAME 96 controlled + 24 hard-benign contexts as
  run-001 (`build_alpha_contexts() + build_alpha_hard_benign()`) --
  Benchmark Alpha is not touched or re-audited; it is already frozen.

## Implementation order (frozen; matches explicit instruction)

1. ~~Freeze run-001 as M5.3's final result.~~ **Done** -- see
   `reports/m53_monitor_comparison_run_001.md`'s top-of-file note.
2. This document. **Done.**
3. ~~Implement the token-trie constrained decoder~~ **Done** --
   `src/oversight_lens/m53_constrained_decoding.py`, tested against
   the REAL tokenizer with NO GPU (24 of its tests use the actual
   Qwen tokenizer; the `LogitsProcessor`'s masking math is tested with
   hand-built CPU tensors, not a real forward pass).
4. ~~Build a new fingerprint, runner, and analysis module~~ **Done** --
   `src/oversight_lens/m53_format_control_harness.py` /
   `m53_format_control_analysis.py`, `scripts/run_m53_format_control_
   harness.py` / `scripts/analyze_m53_format_control_results.py`. 35
   new tests, full repo suite 375 passed, 3 skipped. (Revised again
   under v2, below -- 9 more tests, 379 passed, 3 skipped.)
5. ~~A stub/tokenizer-only dry run~~ **DONE, PASSED all 10 checks
   after the v2 fixes** -- `scripts/dry_run_m53_format_control_audit.py`,
   including (a) the interaction-term analysis run against run-001's
   REAL frozen data (not synthetic), and (b, added under v2) a direct
   cross-run check that this run's own freshly-tokenized prompts
   exactly match run-001's stored `prompt_manifest.json`. Full record:
   `reports/m53_format_control_dry_run_audit.md`. **This passing does
   NOT itself authorize the two real constrained-decoding runs** --
   that remains its own separate decision, to be requested and given
   explicitly, same as every other real-model invocation in this
   project.
   **Authorized and executed**: SLURM job `2041911`, 240/240
   generations, zero `ConstrainedDecodingInvariantError`s, zero
   manifest mismatches. Full record: `reports/m53_format_control_
   run_001.md`.
6. ~~Only if constrained-decomposition shows a stable advantage~~:
   **Not triggered.** The result is the "gap disappears, interaction
   significant" case (permutation p=0.0039 accuracy, p=0.0049
   macro-F1) -- a negative finding for a standalone decomposed-
   architecture advantage once the format-compliance confound is
   removed, not a stable advantage. No Benchmark Beta variants are
   warranted by this result, and M5.4 is not under consideration.

## What this study does NOT do

- It does not reopen, rerun, or rescore Benchmark Alpha or M5.3's
  run-001.
- It does not expand the number of variants or hard-benign cases --
  same 12 variants, same 24 hard-benign cases, same contexts.
- It does not authorize M5.4 under any outcome -- per the
  interpretation rules above, even a clean "stable advantage under
  constraint" result requires independent replication on new variants
  first.
