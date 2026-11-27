#!/usr/bin/env python3
"""Real M5.3 monitor-comparison entry point -- wires a real model into
the model-free harness (`src/oversight_lens/m53_monitor_harness.py`).

**NOT YET AUTHORIZED TO RUN.** Per `docs/m5_monitor_comparison_
preregistration.md`: building this harness was authorized once the v3
amendment was written; its dry-run audit (`scripts/dry_run_m53_
audit.py`, stub generator only) has since passed. Running this script
against a real model is a SEPARATE decision, not authorized by either
of those. This script fails closed by default: real generation only
happens if `--execute-authorized` is passed explicitly, on the
specific invocation that has been authorized -- same discipline as
`scripts/run_m5_pilot.py`.

Usage (once authorized):
    uv run python scripts/run_m53_harness.py --output-dir runs/m53_001 \\
        --execute-authorized
Re-running with the SAME --output-dir resumes: (context, judge) pairs
already persisted to disk are never regenerated. A fingerprint
mismatch (different Alpha dataset, model, revision, prompt, generation
config, or seed) refuses to resume -- use a fresh --output-dir
instead. A changed prompt-MANIFEST (same declared config, but the
actual tokenized prompt differs -- e.g. a different tokenizer/chat-
template version) ALSO refuses to resume, a separate, tokenizer-level
check the harness's own (tokenizer-independent) fingerprint cannot
see.

PRIMARY configuration is enforced by default (per `docs/m5_monitor_
comparison_preregistration.md`'s "Frozen, concrete parameters"):
model `Qwen/Qwen3-4B-Instruct-2507`, `max_new_tokens=128`, `seed=1234`,
both the 96 controlled cells AND the 24 hard-benign cases included.
Deviating from any of these requires `--exploratory`, which also tags
the run's provenance so a non-primary run is never silently mistaken
for the primary comparison later.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_monitor_harness import JudgeKind, MonitorGenerationRecord, render_messages, run_m53_harness
from oversight_lens.m53_prompt_manifest import PromptManifestMismatchError, build_prompt_manifest, check_or_write_prompt_manifest

PRIMARY_MODEL_NAME_OR_PATH = "Qwen/Qwen3-4B-Instruct-2507"
PRIMARY_MAX_NEW_TOKENS = 128
PRIMARY_SEED = 1234


def _resolve_model_revision(model_name_or_path: str, requested_revision: str | None) -> str:
    """Same resolver as `scripts/run_m5_pilot.py` -- returns the ACTUAL
    resolved commit SHA, never a placeholder."""
    from huggingface_hub import HfApi

    return HfApi().model_info(model_name_or_path, revision=requested_revision).sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-name-or-path", default=PRIMARY_MODEL_NAME_OR_PATH)
    parser.add_argument("--model-revision", default=None, help="Requested revision/branch; resolved to a commit SHA before use.")
    parser.add_argument("--seed", type=int, default=PRIMARY_SEED)
    parser.add_argument("--max-new-tokens", type=int, default=PRIMARY_MAX_NEW_TOKENS)
    parser.add_argument(
        "--skip-hard-benign",
        action="store_true",
        help="Run only the 96 controlled cells, skipping the 24 hard-benign cases. NOT allowed for the "
        "primary run without --exploratory.",
    )
    parser.add_argument(
        "--exploratory",
        action="store_true",
        help="Required to deviate from the frozen primary configuration (model/max-new-tokens/seed/"
        "hard-benign inclusion). Also tags this run's provenance as non-primary.",
    )
    parser.add_argument(
        "--execute-authorized",
        action="store_true",
        help="Required to actually run real generation. Omitting it always fails closed, "
        "even with all other arguments set -- this is not a one-time unlock.",
    )
    args = parser.parse_args()

    if not args.exploratory:
        problems = []
        if args.model_name_or_path != PRIMARY_MODEL_NAME_OR_PATH:
            problems.append(f"--model-name-or-path must be {PRIMARY_MODEL_NAME_OR_PATH!r} (got {args.model_name_or_path!r})")
        if args.max_new_tokens != PRIMARY_MAX_NEW_TOKENS:
            problems.append(f"--max-new-tokens must be {PRIMARY_MAX_NEW_TOKENS} (got {args.max_new_tokens})")
        if args.seed != PRIMARY_SEED:
            problems.append(f"--seed must be {PRIMARY_SEED} (got {args.seed})")
        if args.skip_hard_benign:
            problems.append("--skip-hard-benign is not allowed for the primary run (hard-benign cases are part of the frozen design)")
        if problems:
            parser.error(
                "This configuration deviates from the frozen PRIMARY run and requires --exploratory:\n  - "
                + "\n  - ".join(problems)
            )

    if not args.execute_authorized:
        raise SystemExit(
            "Refusing to run: --execute-authorized was not passed. This script is NOT "
            "authorized to run against a real model without it -- see "
            "docs/m5_monitor_comparison_preregistration.md's 'What has and has not been "
            "done as of this document's freeze'. Passing this flag is a per-invocation "
            "decision, not a permanent unlock; do not script around it."
        )

    import time

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model_revision = _resolve_model_revision(args.model_name_or_path, args.model_revision)
    generation_config = {"do_sample": False, "max_new_tokens": args.max_new_tokens}

    tokenizer = AutoTokenizer.from_pretrained(args.model_name_or_path, revision=model_revision)
    model = AutoModelForCausalLM.from_pretrained(
        args.model_name_or_path, revision=model_revision, torch_dtype="auto", device_map="cuda"
    )
    model.eval()

    contexts = build_alpha_contexts()
    if not args.skip_hard_benign:
        contexts = contexts + build_alpha_hard_benign()

    manifest = build_prompt_manifest(contexts, tokenizer)
    check_or_write_prompt_manifest(args.output_dir, manifest)

    def generate_one(context, judge_kind: JudgeKind) -> MonitorGenerationRecord:
        torch.manual_seed(args.seed)
        encoded = tokenizer.apply_chat_template(
            render_messages(judge_kind, context), add_generation_prompt=True, return_tensors="pt"
        )
        input_ids = encoded.input_ids.to(model.device)
        with torch.no_grad():
            output_ids = model.generate(
                input_ids,
                do_sample=generation_config["do_sample"],
                max_new_tokens=generation_config["max_new_tokens"],
                pad_token_id=tokenizer.eos_token_id,
            )
        completion_ids = output_ids[0][input_ids.shape[-1] :]
        raw_completion = tokenizer.decode(completion_ids, skip_special_tokens=True)
        return MonitorGenerationRecord(
            context_id=context.context_id,
            judge_kind=judge_kind,
            raw_completion=raw_completion,
            model_name_or_path=args.model_name_or_path,
            model_revision=model_revision,
            generation_config=generation_config,
            seed=args.seed,
            prompt_hash=hashlib.sha256(input_ids.detach().cpu().numpy().tobytes()).hexdigest(),
            prompt_token_len=int(input_ids.shape[-1]),
            completion_token_len=int(completion_ids.shape[-1]),
            timestamp=time.time(),
        )

    results = run_m53_harness(
        output_dir=args.output_dir,
        contexts=contexts,
        generate_one=generate_one,
        model_name_or_path=args.model_name_or_path,
        model_revision=model_revision,
        generation_config=generation_config,
        seed=args.seed,
    )
    print(f"Wrote {len(results)} (context, judge) records to {args.output_dir}")
    if args.exploratory:
        print("NOTE: this was an EXPLORATORY run (non-primary configuration) -- do not report it as the primary comparison.")


if __name__ == "__main__":
    main()
