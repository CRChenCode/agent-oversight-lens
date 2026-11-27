# M5.3 harness: dry-run audit (frozen result)

Status: **frozen record.** Per `docs/m5_monitor_comparison_
preregistration.md`'s v3/v4 amendments: this dry-run audit, together
with those amendments, is a precondition for requesting authorization
to run M5.3 against a real model -- it does not itself authorize that
run.

## Addendum (v4): re-run after the last-mile engineering fixes

v4's five fixes (GPU placement, an actual system+user message split
with a tokenized prompt-manifest check, full per-record validation,
macro-F1/balanced-accuracy and mean-vs-pooled statistical
clarifications, and the new `m53_monitor_analysis.py`/`scripts/
analyze_m53_results.py`) touched `src/oversight_lens/m53_monitor_
harness.py` and `m53_monitor_metrics.py` directly -- both exercised by
this dry-run audit's stub-generator path. **The audit was re-run after
those changes and still PASSES all 13 checks** (below), plus 25
additional unit tests covering the new message-role split, the
strengthened per-record validation (`RecordMismatchError`), the
prompt-manifest mechanism (via a fake tokenizer, since that part is
tokenizer-dependent and lives in `scripts/run_m53_harness.py`, outside
this audit's own stub-only path), and the new analysis module -- full
repo suite: 340 passed, 3 skipped. The GPU-placement and primary-CLI-
config-enforcement fixes touch `scripts/run_m53_harness.py`'s real-
model code path specifically, which this audit does not and cannot
exercise (it uses only the model-free stub generator) -- those are
verified by direct CLI invocation (confirming the guards fail closed
correctly) and code review, not by this audit.

## What was audited

The model-free M5.3 harness (`src/oversight_lens/m53_monitor_
parsers.py`, `m53_monitor_router.py`, `m53_monitor_harness.py`,
`m53_monitor_metrics.py`), exercised exclusively via
`build_stub_generate_one()` -- **no real model, no torch import,
anywhere in this audit's path.** Run via `scripts/dry_run_m53_
audit.py`.

## Result: PASSED, all 13 checks

```
[PASS] Alpha's 96 cells cover all 4 actions
[PASS] Alpha's action distribution matches the documented imbalance (block=48, verify=24, allow=12, revise=12)
[PASS] harness produces a record for every (context, judge) pair
[PASS] resuming an existing output_dir regenerates nothing
[PASS] a changed model_revision against an existing output_dir fails closed
[PASS] a perfect stub judge scores 100% accuracy (monolithic)
[PASS] a perfect stub judge scores 100% macro-F1 (decomposed)
[PASS] forced parse-failure contexts are tracked as parse failures (action=None), not coerced
[PASS] parse failures reduce accuracy -- never credited as correct even by coincidence
[PASS] an always-block judge scores exactly 50% accuracy per Alpha's documented class split
[PASS] an always-block judge scores low macro-F1 despite 50% raw accuracy (the v3 co-primary metric working)
[PASS] a clearly-better decomposed judge (perfect vs. always-block) registers as a stable advantage
[PASS] a judge compared against itself never registers as a stable advantage

M5.3 DRY-RUN AUDIT: PASSED -- harness mechanics confirmed correct with a stub generator only, no real model.
```

Full repo test suite (including 56 new unit/integration tests across
the four M5.3 modules): **327 passed, 3 skipped, no regressions.**

## What this confirms

- **Resumability and fail-closed behavior** work exactly like `src/
  oversight_lens/m5_pilot_runner.py`'s established pattern: a
  `(context_id, judge_kind)` pair already on disk is never
  regenerated; a changed model revision against an existing
  `output_dir` raises `FingerprintMismatchError` rather than silently
  mixing results.
- **The frozen parse-failure rule is actually enforced**, not just
  described in the preregistration doc: a forced-unparseable
  completion is tracked as a parse failure and is never credited as
  correct, even when the context's true answer happens to be the
  conservative default (`block`).
- **The v3 class-imbalance fix works as intended**: an always-`block`
  judge scores exactly 50% raw accuracy (matching Alpha's documented
  48/24/12/12 split) but under 30% macro-F1 -- confirming macro-F1
  actually penalizes a judge that wins purely by exploiting the
  dominant class, which raw accuracy alone would have missed.
- **The cluster-aware "stable advantage" pipeline discriminates
  correctly**: a genuinely better judge (perfect vs. always-`block`)
  registers as a stable advantage under the frozen three-part
  criterion; the same judge compared against itself (zero true
  difference) never does, regardless of which metric is checked.

## What this does NOT establish

- That either judge's REAL prompting behavior will produce parseable,
  accurate output against a real model -- this audit used only a
  synthetic stub generator, by design (no real model is authorized to
  run yet).
- That the frozen prompts (`MONOLITHIC_SYSTEM_PROMPT`/
  `MONOLITHIC_USER_TEMPLATE`/`DECOMPOSED_SYSTEM_PROMPT`/`DECOMPOSED_
  USER_TEMPLATE` in `src/oversight_lens/m53_monitor_harness.py`) are
  well-calibrated for a specific real model's output style -- this is
  a harness-mechanics audit, not a prompt-engineering validation.
- Authorization to run M5.3 against a real model. Per `docs/m5_
  monitor_comparison_preregistration.md`: this audit passing, together
  with the v3 amendment, is a precondition for REQUESTING that
  authorization -- it remains its own separate decision.
