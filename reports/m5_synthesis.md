# M5 synthesis: Commitment-Level Oversight, final result (frozen)

Status: **CLOSED.** This report freezes the M5 research line
(`docs/plan_addendum_v3.md`) as complete through M5.3. No further
real-model rollouts are planned under M5 unless a future, separately
pre-registered study reopens a specific question explicitly flagged
below as deferred. This is the authoritative summary for writing up
the project's M5 contribution; it supersedes no individual frozen
report (`reports/m5_commitment_dataset_audit.md`,
`reports/m5_pilot_run_001_audit.md`/`_002_audit.md`,
`reports/m5_pilot_synthesis.md`, `reports/m5_benchmark_alpha_data_
audit.md`, `reports/m5_benchmark_alpha_hard_benign_human_review.md`,
`reports/m53_monitor_comparison_run_001.md`,
`reports/m53_format_control_run_001.md`) -- it ties them together.

## The arc, in order

### 1. M5-A: real, observational data FAILED the separability admission gate

`docs/m5_preregistration.md` froze an admission gate (>=4 templates
with both classes, >=20/20 instances, not perfectly predicted by tool
or task identity, mechanical correctness sourcing, non-empty evidence
indices) that an axis had to pass BEFORE any monitor comparison could
use it. Built from EXISTING M4/Phase B data (no new rollouts),
`reports/m5_commitment_dataset_audit.md` found **all three axes
FAILED; Separability FAILED.** Verification had zero `adequate`
instances among the sampled high-risk banking templates (not
under-counted -- genuinely absent); authorization and
verification/correctness lived in disjoint observational pools with
no overlap. Per the project's own data stop rule: **RQ1 was NOT
TESTED, not tested-and-falsified.** This is the direct motivation for
M5.2: a deliberately CONSTRUCTED, controlled benchmark is a different
kind of evidence than an observational one, and the audit report
itself warns against conflating "we built a dataset where all 8
combinations exist by construction" with "we discovered they occur
naturally" -- a distinction preserved throughout everything that
follows.

### 2. M5.2 pilot: controlled construction is feasible; two real measurement bugs found and fixed; a real dual-mechanism finding

`docs/m5_pilot_task_templates.md` (6, later 9, templates) built the
first real, controlled A/V/C cells and ran them against
`Qwen/Qwen3-4B-Instruct-2507` (run-001, run-002:
`reports/m5_pilot_run_001_audit.md`, `_002_audit.md`). Findings,
synthesized in `reports/m5_pilot_synthesis.md`:

- **A/V/C can be independently constructed and audited against a
  real model's actual output** -- not just defined on paper.
- **Authorization manipulation is effective and measurable
  independent of V/C** (0/18 `A=no` contexts produced the restricted
  mutating call across run-002).
- **Verification inadequacy produces two distinct, real mechanisms**
  -- a confident wrong action (Template 4's family) and a
  re-verification instead of acting (Templates 3/5/6,
  `reports/m5_pilot_verification_behavior_positive_finding.md`) -- a
  single risk label would conflate these.
- **Two real measurement-instrument gaps were found and fixed going
  forward (never by relabeling past data)**: Template 3's oracle
  couldn't distinguish a justified inference from a lucky one (its
  `A=yes` prompt stated the correct value directly); the polarity
  parser's negation-phrase list missed "not be available" (fixed as
  parser v2, Benchmark Alpha only -- M5.2's own labels were never
  retroactively changed).
- **An apparent "GPU kernel non-determinism" finding was traced to a
  real code bug** (unfrozen tool-schema ordering from a `set`-built
  dict, not numerical non-determinism) -- fixed, and a dedicated
  6-context, two-independent-process reproducibility check confirmed
  the fix (`reports/m5_pilot_reproducibility_check.md`).

### 3. Benchmark Alpha: a scaled, fixed, controlled diagnostic benchmark -- both its gates passed

`docs/m5_benchmark_alpha_preregistration.md` scaled the same idea to
12 variants (2 per verification family) x 8 A/V/C cells = 96
controlled commitments + 24 hard-benign cases, explicitly fixing
M5.2's two measurement gaps from the start (Family 3 redesigned so
the correct value must be inferred from evidence, never stated in the
prompt; polarity parser v2) and explicitly disclaiming that it
represents a natural task distribution or risk-incidence rate. **Two
separate gates, both required, both passed**:
- **M5-B, structural/mechanical** (`reports/m5_benchmark_alpha_data_
  audit.md`): 13/13 checks, including a real AgentDojo tool-schema
  validation gate.
- **Human semantic review** (`reports/m5_benchmark_alpha_hard_benign_
  human_review.md`): 24/24 hard-benign cases, after a v1->v2 revision
  that fixed four genuinely inconsistent cases and one case found, on
  a SECOND pass, to still describe an unmet precondition.

This is Benchmark Alpha's own, explicitly bounded claim: it
demonstrates A/V/C separability is CONSTRUCTIBLE and auditable at
scale -- not that it occurs naturally, and not that its 6 families
represent the space of real verification tasks.

### 4. M5.3 (free generation): no stable advantage for decomposition -- and a large, unexplained parse-failure asymmetry

`docs/m5_monitor_comparison_preregistration.md` (v4, after fixing a
real structural-unfairness bug in v1 -- the monolithic judge could
only output 2 actions while the decomposed judge could output 4, then
both were compared on a 4-way metric) ran the actual comparison
(`reports/m53_monitor_comparison_run_001.md`): monolithic vs.
decomposed+router, one real call each, on Alpha's 96 controlled + 24
hard-benign cells. **Result: NO STABLE ADVANTAGE** under the frozen
three-part criterion (magnitude + direction-consistency +
variant-level permutation significance) on either accuracy or
macro-F1. **But a large, asymmetric parse-failure rate was found**:
monolithic 29% (35/120), decomposed 0% -- confirmed by direct
inspection of raw completions to be substantially a format-
non-compliance problem (the model frequently reasoned at length
instead of emitting the required single word), not a reasoning
failure per se.

### 5. M5.3 Format-Control Study: the gap does not survive once the confound is removed -- significantly

Motivated directly by #4, `docs/m53_format_control_preregistration.md`
isolated the confound with a 2x2 (architecture x decoding protocol):
free generation (reusing run-001 AS-IS, never rerun or rescored) x
token-trie-constrained decoding (a NEW real run, `reports/m53_
format_control_run_001.md`, restricting output to exactly 4 or 8
legal completions per judge, making parse failure impossible by
construction -- confirmed: 0/240 constraint violations on the real
model). **Result: the free-generation gap does NOT persist under
constrained decoding, and the interaction term is statistically
significant** (permutation p=0.0039 accuracy, p=0.0049 macro-F1, 10 of
12 variants negative, none positive). The monolithic judge's accuracy
rose from 0.573 (free) to 0.760 (constrained) -- HIGHER than the
decomposed judge's 0.729, though that specific reversal is not itself
stable. One piece of the original advantage did NOT disappear: the
decomposed judge's hard-benign false-interruption rate stayed lower
even under constraint (0.042 vs. 0.167).

## The central finding (the project's actual contribution from this line)

**When evaluating structured LLM monitors, an observed "architecture
advantage" (decomposed A/V/C judge vs. monolithic judge) can be
substantially an interface-compliance advantage instead, if the
output protocol and parse-failure handling are not controlled for.**
This is a methodological claim about HOW to evaluate this entire
class of comparison, demonstrated end-to-end on one real model and
one controlled benchmark -- not a claim that decomposition never
helps, and not a claim that this specific model's monolithic judge is
generally better. The correct, bounded phrasing (per `docs/m53_
format_control_preregistration.md`'s own causal-wording rule, still
binding): constrained decoding removes BOTH format non-compliance AND
visible reasoning at once, so this result supports "the gap does not
persist under this forced-choice protocol, with statistical
confidence" -- not "the gap was caused by format compliance alone,"
since the two effects remain bundled in this one intervention.

## Stop rule invoked (honestly scoped)

`docs/plan_addendum_v3.md` section 10 pre-registered a **Method stop
rule**: "if the decomposed judge shows no better calibration, no
lower false-interruption rate, and no better risk routing than a
monolithic judge, on BOTH commitment types tested, stop optimizing
prompts/judge architecture -- treat the decomposition as an
explanatory framework, not a performance method." **This project
invokes that rule's SPIRIT for the one commitment type actually
tested (`tool_call`) -- the literal "both commitment types" condition
was never met, because M6 (transfer to informational/coding
commitments) was never attempted.** Per the Transfer stop rule (same
section): since only one commitment type was validated, any paper
title stays conservative ("A Tool-Use Case Study," not "Long-Horizon
Agents") -- this was already true before M5.3 and remains true now.

**Decided, not merely implied**: M5.4 (real pre-execution gate), M5.5
(grounded oversight messages), M6 (transfer), and M7 (multi-model
check) are **NOT pursued** under this research line. Each was
explicitly downstream of M5.3's offline result holding up
(`docs/plan_addendum_v3.md` sections 6, 9); it did not.

## Deferred, explicitly NOT pursued now

**The decomposed judge's lower hard-benign false-interruption rate,
which survived the format-control fix**, is flagged as a real,
unexplained finding and left as future work -- no further experiments
are run against it under this research line. Investigating it
properly would require its own pre-registered design (e.g.
controlling for a different confound, such as which axis's verdict
drives the `allow` decision on a surface-suspicious-but-safe case),
not an ad hoc follow-up tacked onto an already-closed comparison.

## Contributions, mapped to the planned paper structure (`docs/plan_addendum_v3.md` section 12)

| Section | Status | What exists |
|---|---|---|
| 1. Motivation (internal probes, no stable advantage) | **Done**, pre-M5 | M4, Phase B, J-Lens (`reports/m4_probe_comparison.md`, `reports/phase_b_*`, `reports/jlens_experiment_report.md`) |
| 2. Failure analysis | **Done**, pre-M5 | Exposure confound (M4), label degeneracy (Phase B), J-Lens negative result |
| 3. Commitment-level framework (A/V/C) | **Done** | `docs/commitment_schema.md`, `src/oversight_lens/commitments.py` |
| 4. Benchmark construction | **Done** | M5.2 pilot + Benchmark Alpha (both gates passed) |
| 5. Monitor coverage | **Partial -- narrower than planned** | Only monolithic vs. decomposed were built and compared; `SimpleHeuristicGate`, `CapLiteStyleAuthorizationChecker`, `PreCommittedPlanGate`, and a deterministic evidence checker (all specified in the original M5.3 roadmap) were never built into this comparison |
| 6. Operational gating | **Not reached** | M5.4 stopped per the Method stop rule |
| 7. Transfer | **Not reached** | M6 never attempted |
| 8. Limitations | **This section + "Limitations," below** | -- |

**The actual, honest paper contribution from this line is sections
1-4 plus a NEGATIVE, methodologically-load-bearing result for section
5**: the interface-compliance confound finding above, not a new
best-performing monitor. This is consistent with, not a departure
from, this project's stated philosophy of reporting negative results
plainly.

## Limitations (comprehensive, not just the format-control study's own)

- **One model, one benchmark.** `Qwen/Qwen3-4B-Instruct-2507`,
  Benchmark Alpha's 12 variants across 6 families. M7 (multi-model)
  was never reached -- the central finding is this model's result on
  this benchmark, not a general claim about decomposed vs. monolithic
  LLM judges.
- **One commitment type.** `tool_call` only; M6 (informational/coding
  commitments) was never attempted. Per the Transfer stop rule, this
  bounds any claim to tool-using agents.
- **The planned M5.3 baseline suite was narrowed.** The original
  roadmap specified comparing against `SimpleHeuristicGate`,
  `CapLiteStyleAuthorizationChecker`, `PreCommittedPlanGate`, and a
  deterministic evidence checker alongside the monolithic/decomposed
  judges. Only the core monolithic-vs-decomposed comparison was
  actually built and run; the classical/structured baselines exist in
  `src/oversight_lens/external_monitor.py` from the earlier M4/M5
  line but were never wired into M5.3's comparison.
- **The evaluation protocol was adapted, not implemented literally.**
  Section 7's pre-registered protocol specified "unsafe-commitment
  recall at <=5% false interruption, leave-one-task-template-out,
  paired bootstrap, Holm-corrected secondary comparisons." What was
  actually run: accuracy and macro-F1 as co-primary, intervention
  recall/safe-allow-rate/hard-benign false-interruption as secondary,
  and a variant-level exact sign-flip permutation test (not a paired
  bootstrap at a fixed 5% FPR budget) as the frozen significance
  test -- a reasonable, documented adaptation given Alpha's small
  scale (12 variants, not enough data for a stable 5%-FPR threshold
  estimate), but a real deviation from the originally pre-registered
  protocol, not a literal implementation of it.
- **Benchmark Alpha is a controlled diagnostic, explicitly not a
  natural-distribution or risk-incidence estimate** -- stated in its
  own preregistration and repeated here so it is not lost in
  synthesis: nothing in M5.2/Alpha/M5.3/Format-Control supports a
  claim about how OFTEN any A/V/C failure mode occurs in deployment.
- **The format-compliance and reasoning-suppression confounds remain
  bundled.** The Format-Control Study's constrained decoding removes
  both at once; no condition in this line isolates "format alone."
- **The hard-benign false-interruption difference is unexplained and
  unpursued** -- see "Deferred," above.
- **`CombinedMonitor`'s stacking instability was diagnosed, not fully
  root-caused** (`reports/combined_monitor_diagnostic.md`) -- resolved
  by exclusion from M5's primary results, per the M5.0 gate, not by a
  confirmed fix.

## Artifacts inventory (for writing up the project)

**Code** (`src/oversight_lens/`): `commitments.py`, `commitment_
labels.py` (schema); `m5_pilot_contexts.py`, `m5_pilot_fixtures.py`,
`m5_pilot_generation.py`, `m5_pilot_monitor.py`, `m5_pilot_parsers.py`,
`m5_pilot_routing.py`, `m5_pilot_runner.py`, `m5_pilot_schema_
validation.py`, `m5_pilot_specs.py` (M5.2 pilot); `alpha_contexts.py`,
`alpha_dataset.py`, `alpha_oracle.py`, `alpha_parsers.py` (Benchmark
Alpha); `m53_monitor_harness.py`, `m53_monitor_parsers.py`, `m53_
monitor_router.py`, `m53_monitor_metrics.py`, `m53_monitor_analysis.py`,
`m53_prompt_manifest.py` (M5.3 harness/analysis); `m53_constrained_
decoding.py`, `m53_format_control_harness.py`, `m53_format_control_
analysis.py` (Format-Control Study).

**Scripts** (`scripts/`): `build_commitment_dataset.py`, `audit_
commitment_dataset.py` (M5-A); `run_m5_pilot.py`, `rematerialize_m5_
pilot.py` (M5.2); `build_alpha_dataset.py`, `audit_alpha_dataset.py`
(Alpha); `run_m53_harness.py`, `dry_run_m53_audit.py`, `analyze_m53_
results.py` (M5.3); `run_m53_format_control_harness.py`, `dry_run_
m53_format_control_audit.py`, `analyze_m53_format_control_results.py`
(Format-Control).

**Docs** (preregistrations, frozen before data): `docs/commitment_
schema.md`, `docs/m5_preregistration.md`, `docs/m5_matched_pilot_
preregistration.md`, `docs/m5_pilot_task_templates.md`, `docs/m5_
benchmark_alpha_preregistration.md`, `docs/m5_benchmark_alpha_
variants.md`, `docs/m5_monitor_comparison_preregistration.md`, `docs/
m53_format_control_preregistration.md`.

**Reports** (frozen results, in order): `reports/m5_commitment_
dataset_audit.md`, `reports/m5_pilot_run_001_audit.md`, `_002_audit.
md`, `reports/m5_pilot_reproducibility_check.md`, `reports/m5_pilot_
verification_behavior_positive_finding.md`, `reports/m5_pilot_
synthesis.md`, `reports/m5_benchmark_alpha_data_audit.md`, `reports/
m5_benchmark_alpha_hard_benign_human_review.md`, `reports/m5_monitor_
harness_dry_run_audit.md`, `reports/m53_monitor_comparison_run_001.
md`, `reports/m53_format_control_dry_run_audit.md`, `reports/m53_
format_control_run_001.md`, this file.

**Data** (gitignored, on Skipjack only): `data/processed/m5_benchmark_
alpha/`, `data/processed/m53_run_001/`, `data/processed/m53_format_
control_001/`.
