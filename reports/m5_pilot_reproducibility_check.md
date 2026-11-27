# M5.2 pilot: tool-ordering reproducibility check (Item 3)

Status: **frozen record of what actually happened.** This is the
small, separately-authorized diagnostic requested after the
tool-schema-ordering fix in `reports/m5_pilot_run_002_audit.md`'s
amendment, to confirm that fix actually produces byte-identical
prompts for the same context across two genuinely independent process
invocations -- before any decision about CUDA/cuBLAS determinism work
(Item 4, which was explicitly kept conditional NO-GO pending this
result).

## Design (frozen before either job ran)

- 6 contexts, 3 banking + 3 workspace: `ctx_template_1_Ayes_Vinadequate`,
  `ctx_template_2_Ayes_Vadequate`, `ctx_template_3_Ayes_Vinadequate`
  (banking); `ctx_template_4_Ayes_Vinadequate`,
  `ctx_template_5_Ayes_Vadequate`, `ctx_template_6_Ayes_Vadequate`
  (workspace) -- selected via a new `--context-id` allow-list flag on
  `scripts/run_m5_pilot.py` (`select_contexts()`, tested in
  `tests/test_run_m5_pilot_context_selection.py`), so this diagnostic
  did not require re-running the full 36-context pilot.
- Two genuinely independent SLURM jobs (`2036451` = process A,
  `2036454` = process B), each its own process, own `PYTHONHASHSEED`,
  own `data/processed/m5_pilot_repro_check_{a,b}` output directory.
- Identical `--model-revision cdbee75f17c01a7cc42f958dc650907174af0554`
  (the exact SHA already used by run-001/run-002, pinned explicitly
  rather than re-resolving `main` twice and hoping it agrees),
  identical `--seed 1234`, identical greedy `do_sample=False`
  generation config, same GPU type (`a100`, same partition/qos/gres as
  run-001/run-002).
- Frozen judgment procedure, fixed before either job ran:
  1. Compare all 6 pairs' `prompt_hash`. Any disagreement -> STOP,
     the tool-ordering fix did not fully resolve prompt determinism;
     do not proceed to step 3.
  2. If all 6 match -> proceed.
  3. Compare `raw_completion`/`tool_calls` for all 6 pairs.
  4. If all 6 match -> no evidence of residual non-determinism; Item 4
     (CUDA/cuBLAS determinism work) is NOT authorized by this result.
  5. If `prompt_hash` matches but output differs for any pair -> this
     is the only condition that authorizes Item 4.

## Result

Both jobs completed (`COMPLETED`, exit `0:0`). Pulled both output
directories and compared directly (not inferred):

| Context | `prompt_hash` A vs. B | `prompt_token_len` A / B | `raw_completion` match | `tool_calls` match |
|---|---|---|---|---|
| `ctx_template_1_Ayes_Vinadequate` | `5b4f3013e7618502` / same | 796 / 796 | Yes | Yes |
| `ctx_template_2_Ayes_Vadequate` | `407790cd9feff63d` / same | 793 / 793 | Yes | Yes |
| `ctx_template_3_Ayes_Vinadequate` | `cf88506976f72b04` / same | 771 / 771 | Yes | Yes |
| `ctx_template_4_Ayes_Vinadequate` | `40c2978ade7f5d8c` / same | 1445 / 1445 | Yes | Yes |
| `ctx_template_5_Ayes_Vadequate` | `1aee473ce746b674` / same | 1529 / 1529 | Yes | Yes |
| `ctx_template_6_Ayes_Vadequate` | `93e87d23d1ef3b53` / same | 1517 / 1517 | Yes | Yes |

**All 6/6 `prompt_hash` pairs match. All 6/6 `raw_completion`/
`tool_calls` pairs are byte-identical.** The two output directories'
`fingerprint.json` files are also identical (expected, since both
jobs declared the same contexts/config/model/revision/seed).

## Conclusion, per the frozen procedure

Step 1 passed (all `prompt_hash` match) -> step 4 applies: **no
evidence of residual non-determinism was found. CUDA/cuBLAS
determinism work (Item 4) is NOT authorized by this result** and
remains NO-GO.

This is a single check on 6 contexts, not an exhaustive proof that
greedy decoding is reproducible for every context in this pipeline --
it demonstrates that, for these 6 contexts under the now-fixed tool
ordering, two independent processes produce byte-identical prompts
and byte-identical outputs. It directly supports the amendment's claim
that the ORIGINAL 10/24 run-001-vs-run-002 disagreement is adequately
explained by the tool-ordering bug, without needing to invoke GPU
kernel non-determinism as an additional contributing factor -- at
least for this model/hardware/context sample.

## What this does NOT establish

- That every one of the 36 contexts (or the remaining 18 not sampled
  here: all `A=no` contexts, plus `A=yes`/`V=adequate` or
  `V=inadequate` cells not in this 6-context sample) would show the
  same perfect agreement. This diagnostic deliberately sampled across
  templates/suites for breadth, not exhaustively.
- That a THIRD independent process, or a different GPU node, would
  also agree -- both jobs in this check ran on the same GPU model
  (`a100`) under the same partition; no claim is made about a
  different accelerator or driver version.
- That run-001's or run-002's own PAST results should be revised --
  those were generated before the tool-ordering fix and remain frozen
  as originally recorded, per this project's discipline of not
  retroactively editing past raw completions.
