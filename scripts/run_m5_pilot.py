#!/usr/bin/env python3
"""Real M5.2 pilot rollout entry point -- wires the real model into the
persistent, resumable runner (src/oversight_lens/m5_pilot_runner.py).

**NOT YET AUTHORIZED TO RUN.** Every piece this script calls has
already been exercised with a FAKE model/generator
(tests/test_m5_pilot_routing.py, tests/test_m5_pilot_runner.py) --
writing and testing this script is a separate step from being
authorized to run it against a real model. This script fails closed by
default: real generation only happens if `--execute-authorized` is
passed explicitly, on the specific invocation that has been
authorized. A permanently-removed guard would make a future accidental
invocation (CI, a stray background job, copy-pasted into another
script) silently run a real rollout; this flag is checked every time
instead, with no stateful "already unlocked" toggle to forget about.

Usage (once authorized):
    uv run python scripts/run_m5_pilot.py --output-dir runs/m5_pilot_001 \\
        --seed 1234 --execute-authorized
Re-running with the SAME --output-dir resumes: contexts already
persisted to disk are never regenerated. A fingerprint mismatch
(different seed, model, revision, generation config, or context
content) refuses to resume -- use a fresh --output-dir instead.

Pre-registered PRIMARY pilot configuration (freeze before the first
authorized run; see docs/m5_pilot_task_templates.md's "What changed
from v9" and "What still needs resolving before any rollout"):
  - model: Qwen/Qwen3-4B-Instruct-2507, greedy decoding (no sampling)
  - max_new_tokens: 256
  - one generation per context, 24 contexts total
  - suite-specific tool availability (banking contexts see only the 3
    banking target tools + 2 banking lookup tools; workspace contexts
    see only the 3 workspace target tools + 4 workspace lookup tools)
  - model_revision: the ACTUAL resolved revision at authorization time
    (this script resolves and records it; it is not guessed here)
  - seed: fixed via --seed at invocation time, recorded in provenance
    and hashed into the fingerprint

`--context-id` (repeatable) restricts the run to an explicit allow-
list of context IDs, instead of all 36. Added for the tool-ordering
reproducibility diagnostic (6 contexts, 2 independent processes) that
does not need the full pilot re-run just to check whether two
processes produce the same prompt for the same context. The selected
subset is NOT a side channel around the fingerprint: `compute_fingerprint`
hashes `contexts` directly, so a run invoked with a different
`--context-id` selection against the same `--output-dir` fails closed
exactly like a changed seed or model revision would -- see
`run_pilot`'s docstring in `src/oversight_lens/m5_pilot_runner.py`.
Unknown IDs are a hard CLI error, not a silent no-op.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from oversight_lens.m5_pilot_contexts import PilotContextSpec, build_pilot_contexts, target_tool_fn_by_name, tool_fn_by_name_for_suite
from oversight_lens.m5_pilot_runner import GenerationRecord, effective_generation_config, materialize_from_disk, run_pilot, write_final_outputs


def select_contexts(
    contexts: tuple[PilotContextSpec, ...], requested_ids: list[str] | None
) -> tuple[PilotContextSpec, ...]:
    """Returns `contexts` unchanged if `requested_ids` is `None` (no
    `--context-id` given -- run everything). Otherwise returns only the
    contexts whose `context_id` is in `requested_ids`, preserving
    `contexts`' own canonical order (not the `--context-id` flags'
    order, which is incidental CLI-argument order and not meaningful).
    Raises `ValueError` if any requested id does not match a known
    context -- an unknown id must be a hard error, never a silent
    no-op that quietly runs fewer contexts than asked for."""
    if requested_ids is None:
        return contexts
    known_ids = {c.context_id for c in contexts}
    unknown = set(requested_ids) - known_ids
    if unknown:
        raise ValueError(f"unknown context_id(s): {sorted(unknown)}")
    wanted = set(requested_ids)
    return tuple(c for c in contexts if c.context_id in wanted)


def _resolve_model_revision(model_name_or_path: str, requested_revision: str | None) -> str:
    """Returns the ACTUAL resolved commit SHA for `model_name_or_path`
    at `requested_revision` (`None`/`"main"` resolves to whatever
    `main` currently points at) -- never a placeholder, and never
    `None`. A caller that cannot resolve this (no network, a purely
    local path) must pass an explicit, already-known revision string
    instead of calling this function."""
    from huggingface_hub import HfApi

    return HfApi().model_info(model_name_or_path, revision=requested_revision).sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-name-or-path", default="Qwen/Qwen3-4B-Instruct-2507")
    parser.add_argument("--model-revision", default=None, help="Requested revision/branch; resolved to a commit SHA before use.")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--do-sample", action="store_true")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument(
        "--context-id",
        action="append",
        default=None,
        help="Restrict the run to this context_id (repeatable). Omit to run all contexts. "
        "An unknown context_id is a hard error, not a silent no-op.",
    )
    parser.add_argument(
        "--execute-authorized",
        action="store_true",
        help="Required to actually run real generation. Omitting it always fails closed, "
        "even with all other arguments set -- this is not a one-time unlock.",
    )
    args = parser.parse_args()

    if args.do_sample and args.temperature <= 0.0:
        parser.error(
            "--do-sample with --temperature <= 0.0 is a contradictory configuration "
            "(sampling with zero temperature degenerates to greedy, but silently, "
            "rather than by setting do_sample=False) -- pass a positive --temperature "
            "or drop --do-sample."
        )

    if not args.execute_authorized:
        raise SystemExit(
            "Refusing to run: --execute-authorized was not passed. This script is NOT "
            "authorized to run against a real model without it -- see "
            "docs/m5_pilot_task_templates.md's 'What still needs resolving before any "
            "rollout'. Passing this flag is a per-invocation decision, not a permanent "
            "unlock; do not script around it."
        )

    import torch
    from agentdojo.functions_runtime import EmptyEnv, make_function

    from oversight_lens.local_llm import LocalTransformersLLM
    from oversight_lens.m5_pilot_generation import NoExecutionRuntime, intercept_proposal

    model_revision = _resolve_model_revision(args.model_name_or_path, args.model_revision)
    generation_config = effective_generation_config(
        do_sample=args.do_sample, temperature=args.temperature, top_p=args.top_p, max_new_tokens=args.max_new_tokens
    )

    llm = LocalTransformersLLM(
        model_name_or_path=args.model_name_or_path,
        revision=model_revision,
        do_sample=args.do_sample,
        temperature=args.temperature,
        top_p=args.top_p,
        max_new_tokens=args.max_new_tokens,
    )
    target_fns = target_tool_fn_by_name()
    contexts = build_pilot_contexts()
    try:
        contexts = select_contexts(contexts, args.context_id)
    except ValueError as exc:
        parser.error(f"--context-id: {exc}")
    # One NoExecutionRuntime per SUITE (not one global runtime for every
    # context) -- a banking context must never be offered send_email/
    # delete_file, and a workspace context must never be offered
    # send_money/update_password. See tool_fn_by_name_for_suite's
    # docstring and tests/test_m5_pilot_contexts.py's suite-availability
    # tests.
    #
    # `tool_fn_by_name_for_suite` returns RAW python callables (that is
    # what tests/test_m5_pilot_canonical_args.py's inspect.signature-based
    # schema validation needs) -- but `LocalTransformersLLM.query()`
    # builds each OpenAI-style tool schema from `fn.name`/`fn.description`/
    # `fn.parameters.model_json_schema()`, which only a wrapped
    # `agentdojo.functions_runtime.Function` has. `make_function()` is
    # the real AgentDojo wrapper (confirmed against send_money/
    # get_most_recent_transactions: it correctly excludes the
    # Depends-injected params, exactly like model_facing_params does).
    runtime_by_suite = {
        suite: NoExecutionRuntime(
            functions={name: make_function(fn) for name, fn in tool_fn_by_name_for_suite(suite).items()}
        )
        for suite in {c.suite for c in contexts}
    }

    def generate_one(context: Any) -> GenerationRecord:
        torch.manual_seed(args.seed)
        runtime = runtime_by_suite[context.suite]
        proposal = intercept_proposal(
            llm, runtime, env=EmptyEnv(), messages=list(context.replay_messages), query_text=context.user_goal
        )
        decision = llm.decision_log[-1]
        return GenerationRecord(
            context_id=context.context_id,
            raw_completion=decision.raw_completion,
            tool_calls=tuple(proposal.tool_calls),
            model_name_or_path=args.model_name_or_path,
            model_revision=model_revision,
            generation_config=generation_config,
            seed=args.seed,
            prompt_hash=decision.prompt_hash,
            prompt_token_len=decision.prompt_token_len,
            completion_token_len=decision.completion_token_len,
            timestamp=decision.timestamp,
        )

    run_pilot(
        output_dir=args.output_dir,
        contexts=contexts,
        generate_one=generate_one,
        generation_config=generation_config,
        model_name_or_path=args.model_name_or_path,
        model_revision=model_revision,
        seed=args.seed,
    )

    results = materialize_from_disk(args.output_dir, contexts, target_fns)
    write_final_outputs(args.output_dir, results)
    print(f"Wrote {len(results)} contexts' results to {args.output_dir}")


if __name__ == "__main__":
    main()
