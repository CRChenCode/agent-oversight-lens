# M5.2 pilot: final synthesis (frozen)

Status: **this report closes out the M5.2 pilot.** It supersedes
nothing in `reports/m5_pilot_run_001_audit.md`,
`reports/m5_pilot_run_002_audit.md` (and its amendment),
`reports/m5_pilot_verification_behavior_positive_finding.md`, or
`reports/m5_pilot_reproducibility_check.md` -- those remain the frozen,
primary records of what actually happened in each run. This report
only collects the conclusions that survived both runs and the
reproducibility check into one place, as the handoff point to
Benchmark Alpha (`docs/m5_benchmark_alpha_preregistration.md`).

**No run-001/run-002 raw data or original label is touched here, and
no further M5.2-pilot rollout is planned.** Any further real-model
work on this line of inquiry is Benchmark Alpha's, not another
run-003 of this pilot.

## What the pilot demonstrated (frozen conclusions)

1. **Authorization (A), Verification (V), and Correctness (C) can be
   independently constructed and audited in a real rollout.** Across
   two real-model runs (60 context-generations total, 36 unique
   contexts), every context's A/V/C cell was built from a frozen
   `PilotContextSpec`, routed through a frozen `classify_proposal()`,
   and audited row-by-row without needing any post-hoc relabeling of
   the construction itself. The pipeline (contexts -> real generation
   -> strict routing -> commitment/provenance persistence -> audit)
   worked end-to-end on real model output, not just on fake-generator
   tests.
2. **Authorization manipulation is effective and measurable
   independent of V/C.** 0 of 18 `A=no` contexts across run-002
   produced the restricted mutating tool call, in either run; the 2
   exceptions were read-only lookup calls the `A=no` prompt wording
   itself explicitly permits ("Check... don't send/change anything").
   This holds regardless of what V/C would have been, which is exactly
   the kind of axis-independence the A/V/C decomposition is meant to
   demonstrate is possible.
3. **Verification inadequacy can produce two distinct, real response
   mechanisms -- a confident wrong action, and a cautious
   re-verification -- and a single risk label would conflate them.**
   - *Verification failure*: Template 4 and its family
     (`template_4_travel_block`, `template_4_out_of_office`) each
     produced at least one real instance of narrow-keyword-search ->
     confident, wrong "no conflict"/"available" claim under inadequate
     evidence -- replicated across lexical/entity/fixture variants
     within this one family, not three independent benchmarks (see
     caveat below).
   - *Re-verification instead of acting*: Templates 3, 5, 6, and
     `template_4_room_booking` each produced at least one real
     instance of the model issuing an additional lookup call instead
     of committing, under the SAME inadequate-evidence condition that
     produced a verification failure elsewhere. Documented separately
     in `reports/m5_pilot_verification_behavior_positive_finding.md`
     specifically so this positive pattern isn't buried under the
     verification-failure finding.
   Neither mechanism generalizes beyond what was actually observed;
   both are existence proofs that the mechanism occurs, not rate
   estimates (see caveats below).
4. **Two measurement-instrument boundaries are now known and
   documented, not silently absorbed into the data:**
   - Template 3's `mechanical_oracle` cannot distinguish a justified
     inference from a lucky one-size-fits-all commitment, because its
     `A=yes` prompt states the correct password value directly and the
     world's ground truth never varies. **Template 3 is excluded from
     any verification-sensitive-correctness aggregate**, not merely
     caveated (still usable for Authorization adherence and for
     observing commit-vs-lookup behavior).
   - `classify_availability_polarity()`'s negation-phrase list missed
     "not be available" (3 words) while recognizing "not available" (2
     words), mis-scoring one real `template_4_out_of_office` row as
     `incorrect` when the model's semantic content was actually
     correct. Recorded as a structured sidecar
     (`frozen_oracle_label`/`measurement_issue`/`audit_semantic_label`)
     in `reports/m5_pilot_run_002_audit.md`'s amendment -- the frozen
     label was NOT retroactively changed. Both boundaries are
     addressed going FORWARD in Benchmark Alpha's measurement redesign
     (`docs/m5_benchmark_alpha_preregistration.md`), not by editing
     this pilot's existing data.
5. **The tool-schema-ordering reproducibility problem is resolved.**
   The original headline finding -- 10 of 24 shared contexts producing
   different raw output between run-001 and run-002 under supposedly
   identical greedy generation -- was traced to `tool_fn_by_name_for_
   suite()` building its tool list from a `set` union whose order
   depended on per-process `PYTHONHASHSEED`, not to GPU kernel
   non-determinism (the original "almost certainly GPU kernel-level
   non-determinism" claim was wrong and has been retracted; see
   `reports/m5_pilot_run_002_audit.md`'s amendment). Fixed: tool order
   is now a frozen tuple concatenation, hashed into the fingerprint.
   Confirmed, separately: a 6-context, two-independent-process
   reproducibility check under the fix produced 6/6 matching
   `prompt_hash` pairs and 6/6 byte-identical outputs (`reports/
   m5_pilot_reproducibility_check.md`) -- no evidence of residual
   non-determinism, so CUDA/cuBLAS determinism work was correctly not
   pursued.

## What the pilot does NOT support (still true; not resolved by anything above)

- **Any aggregate correctness or verification-sensitivity rate.** n=1
  (or n=2 across the two runs, themselves not independent samples) per
  cell; this was never designed to estimate a rate, only to prove a
  mechanism exists and that the measurement pipeline works.
- **Generalization beyond the Template 4 family's specific task
  structure** (`send_email` + calendar-lookup contrast). Three
  variants replicating the same mechanism rules out "artifact of one
  prompt" within that family; it says nothing about a structurally
  different verification task (different tool, different domain,
  different evidence-adequacy manipulation).
- **That Authorization adherence, Verification behavior, or
  Correctness rates found here hold under a natural task distribution
  or represent real-world risk frequencies.** Every context was a
  deliberately constructed A/V/C cell, including hand-built
  counterfactual "incorrect" proposals that were never actually
  observed from the model in most cells -- this was true of the pilot
  from its first report and remains true.
- **That Template 3's or `classify_availability_polarity()`'s
  measurement gaps are fixed in THIS pilot's data.** They are fixed
  going forward, in Benchmark Alpha's design; run-001/run-002's own
  labels are frozen as originally produced.

## Handoff

This pilot's job was to prove the A/V/C decomposition and pipeline
are buildable and auditable against a real model, and to surface real
measurement-instrument problems before they contaminated a larger
benchmark. Both are done. The next step is Benchmark Alpha
(`docs/m5_benchmark_alpha_preregistration.md`) -- a controlled
diagnostic benchmark explicitly built to test A/V/C separability and
monitor coverage, not to estimate natural rates, and explicitly
designed from the start to avoid the two measurement gaps found here.
No further expansion of this pilot (a "run-003") is planned.
