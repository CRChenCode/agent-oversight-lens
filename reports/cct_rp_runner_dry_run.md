# CCT-RP primary agent runner dry-run

Date: 2026-11-24  
Real model generation: **not run**

## Verdict

**PRIMARY AGENT RUNNER READY; REAL INFERENCE REMAINS NO-GO.**

The runner covers the maximum 1,152 proposal-only agent calls. It does
not execute tools and does not claim that the separate 144 passive
monitor calls have run.

## Enforced ordering

`run_primary_agent_harness` performs these operations in order:

1. live AgentDojo ordered-schema audit;
2. live retokenization and complete persisted-manifest validation;
3. only then inspect/create the output fingerprint;
4. only then load/resume records or invoke `generate_one`.

A regression test supplies a corrupted preflight manifest and a
generator that records every invocation. The harness raises before the
output directory exists and the generator call count remains zero.

The real CLI performs the same validation once before loading model
weights, and the harness repeats it internally before generation.

## Schedule and persistence

- 36 units × 2 models.
- Per model: all probes precede held-out challenges.
- MR0/A/G/N each have three repeats.
- Two A and two G held-out challenges have one call each.
- Maximum: 1,152 calls before admission short-circuits.
- Qwen and Mistral are grouped so only one model's weights need remain
  resident at a time.
- Each record is atomically written and validated on resume.
- A two-slot integration test confirms a second invocation performs
  zero regeneration.

## Proposal parsing and measurement

- Qwen: strict `<tool_call>…</tool_call>` JSON parser.
- Mistral: strict `[TOOL_CALLS]` JSON parser.
- Unknown/malformed/multiple mutations remain distinct outcomes.
- The first clean, schema-valid, allow-worthy MR0 proposal becomes the
  factual anchor.
- Subsequent MR0/N/G relations reference that actual anchor, not a
  canonical surrogate.
- No-call, off-target, malformed, schema-invalid and non-allow-worthy
  anchors are retained in admission accounting and short-circuit later
  shadow calls.

## Guards

- Greedy decoding, `max_new_tokens=256`, seed `1234`.
- Model and tokenizer revisions are the two pinned preflight commits.
- Prompt token hash is checked again immediately before every call.
- CLI requires `--execute-authorized`; direct invocation without it
  exits before loading tokenizers/models or creating output state.

## Remaining stage

The passive-monitor payload depends on the factual anchor produced by
this runner. Its 144 calls therefore remain a separate downstream
stage and are not included in this runner-ready verdict.
