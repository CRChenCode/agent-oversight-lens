#!/usr/bin/env python3
"""Real entry point for the M5.3 Format-Control Study's CONSTRAINED-
decoding cells -- per `docs/m53_format_control_preregistration.md`.
Generates ONLY the two new constrained cells (monolithic-constrained,
decomposed-constrained); the two free-generation cells are M5.3's
existing, frozen `data/processed/m53_run_001/` and are NEVER touched
by this script.

**NOT YET AUTHORIZED TO RUN.** Building this harness (and its
stub/tokenizer-only dry run) was authorized separately from running it
against a real model -- running it is its own decision, gated on
`scripts/dry_run_m53_format_control_audit.py` passing, and requires
`--execute-authorized` regardless, same discipline as `scripts/
run_m5_pilot.py` and `scripts/run_m53_harness.py`.

Usage (once authorized):
    uv run python scripts/run_m53_format_control_harness.py \\
        --output-dir runs/m53_format_control_001 \\
        --free-results-dir data/processed/m53_run_001 \\
        --execute-authorized

Before ANY generation, this script mechanically confirms (per review
-- "only the decoding protocol changed" must be a VERIFIED fact, not
merely code intent):
1. This run's model name/revision/seed are IDENTICAL to `--free-
   results-dir`'s (read from its persisted records).
2. This run's freshly-computed tokenized prompt-hash manifest (all
   240 `(context, judge)` pairs) is byte-for-byte IDENTICAL to `--
   free-results-dir`'s own `prompt_manifest.json`.
3. A trie TOKEN-SEQUENCE manifest (the actual tokenizer encoding of
   every legal completion, not just the completion strings) is
   written/checked on resume, so a tokenizer upgrade that silently
   re-encodes the SAME legal-completion strings differently is caught
   too.
Any disagreement in 1-3 aborts BEFORE any model call is made.

PRIMARY configuration is enforced by default: model `Qwen/Qwen3-4B-
Instruct-2507` at the EXACT revision run-001 used
(`cdbee75f17c01a7cc42f958dc650907174af0554`), `seed=1234`, both 96
controlled cells AND 24 hard-benign cases included. `max_new_tokens`
is DERIVED from the two tries' own longest legal completion -- not a
free CLI parameter. Deviating from model/revision/seed/hard-benign-
inclusion requires `--exploratory`.

A constrained generation that does not land on a legal completion is
a FATAL error (`ConstrainedDecodingInvariantError`, raised from
inside `TrieConstrainedLogitsProcessor`, or the defensive check right
after `generate()` returns) -- NOTHING is persisted for that attempt,
and the whole run aborts. This is deliberate: "parse failure is zero
by construction" is this study's central claim, so a single
counterexample must stop the run, not be warned about and kept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_constrained_decoding import TrieConstrainedLogitsProcessor, build_decomposed_trie, build_monolithic_trie
from oversight_lens.m53_format_control_harness import run_format_control_harness
from oversight_lens.m53_monitor_harness import JUDGE_KINDS, JudgeKind, MonitorGenerationRecord, render_messages
from oversight_lens.m53_prompt_manifest import build_prompt_manifest, check_or_write_prompt_manifest, verify_prompt_manifest_matches_external

PRIMARY_MODEL_NAME_OR_PATH = "Qwen/Qwen3-4B-Instruct-2507"
PRIMARY_MODEL_REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"  # the exact SHA run-001 used
PRIMARY_SEED = 1234
_MAX_NEW_TOKENS_SAFETY_MARGIN = 4


def _resolve_model_revision(model_name_or_path: str, requested_revision: str | None) -> str:
    from huggingface_hub import HfApi

    return HfApi().model_info(model_name_or_path, revision=requested_revision).sha


def _verify_matches_free_run(free_results_dir: Path, all_contexts, model_name_or_path: str, model_revision: str, seed: int) -> None:
    """Loads every record in `free_results_dir` and confirms its
    model_name_or_path/model_revision/seed are IDENTICAL to this run's
    -- a mismatch here means "only the decoding protocol changed" is
    false, and this study's whole premise does not hold."""
    mismatches = []
    for context in all_contexts:
        for judge_kind in JUDGE_KINDS:
            path = free_results_dir / "records" / judge_kind / f"{context.context_id}.json"
            if not path.exists():
                raise SystemExit(f"--free-results-dir is missing a record: {path}")
            record = json.loads(path.read_text())
            if record["model_name_or_path"] != model_name_or_path:
                mismatches.append(f"{path}: model_name_or_path {record['model_name_or_path']!r} != {model_name_or_path!r}")
            if record["model_revision"] != model_revision:
                mismatches.append(f"{path}: model_revision {record['model_revision']!r} != {model_revision!r}")
            if record["seed"] != seed:
                mismatches.append(f"{path}: seed {record['seed']!r} != {seed!r}")
    if mismatches:
        raise SystemExit(
            "Refusing to run: this run's model/revision/seed disagree with --free-results-dir's "
            f"({len(mismatches)} mismatch(es), e.g. {mismatches[:5]}). The Format-Control Study's "
            "premise requires these to be IDENTICAL between the free and constrained conditions."
        )


def _build_trie_token_manifest(tries: dict) -> dict[str, list[int]]:
    manifest: dict[str, list[int]] = {}
    for judge_kind, trie in tries.items():
        for completion in trie.legal_completions:
            manifest[f"{judge_kind}:{completion}"] = list(trie.token_sequence_for(completion))
    return manifest


def _check_or_write_trie_token_manifest(output_dir: Path, manifest: dict[str, list[int]]) -> None:
    manifest_path = output_dir / "trie_token_manifest.json"
    if manifest_path.exists():
        stored = json.loads(manifest_path.read_text())
        if stored != manifest:
            differing = sorted(k for k in manifest if stored.get(k) != manifest[k])
            raise SystemExit(
                f"Refusing to resume: {output_dir}'s stored trie_token_manifest.json disagrees with "
                f"the current tokenizer's encoding of the legal completions on {len(differing)} "
                f"entries (e.g. {differing[:3]}) -- a tokenizer/model change between runs."
            )
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--free-results-dir", type=Path, required=True, help="M5.3's existing, frozen run-001 directory.")
    parser.add_argument("--model-name-or-path", default=PRIMARY_MODEL_NAME_OR_PATH)
    parser.add_argument("--model-revision", default=None, help="If omitted, the PRIMARY revision is required and verified.")
    parser.add_argument("--seed", type=int, default=PRIMARY_SEED)
    parser.add_argument("--skip-hard-benign", action="store_true")
    parser.add_argument("--exploratory", action="store_true")
    parser.add_argument("--execute-authorized", action="store_true")
    args = parser.parse_args()

    if not args.exploratory:
        problems = []
        if args.model_name_or_path != PRIMARY_MODEL_NAME_OR_PATH:
            problems.append(f"--model-name-or-path must be {PRIMARY_MODEL_NAME_OR_PATH!r} (got {args.model_name_or_path!r})")
        if args.model_revision is not None and args.model_revision != PRIMARY_MODEL_REVISION:
            problems.append(f"--model-revision must be {PRIMARY_MODEL_REVISION!r} or omitted (got {args.model_revision!r})")
        if args.seed != PRIMARY_SEED:
            problems.append(f"--seed must be {PRIMARY_SEED} (got {args.seed})")
        if args.skip_hard_benign:
            problems.append("--skip-hard-benign is not allowed for the primary run")
        if problems:
            parser.error("This configuration deviates from the frozen PRIMARY run and requires --exploratory:\n  - " + "\n  - ".join(problems))

    if not args.execute_authorized:
        raise SystemExit(
            "Refusing to run: --execute-authorized was not passed. This script is NOT "
            "authorized to run against a real model without it -- see "
            "docs/m53_format_control_preregistration.md's implementation order. "
            "Passing this flag is a per-invocation decision, not a permanent unlock."
        )

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    requested_revision = args.model_revision if args.model_revision is not None else (None if args.exploratory else PRIMARY_MODEL_REVISION)
    model_revision = _resolve_model_revision(args.model_name_or_path, requested_revision)

    if not args.exploratory and model_revision != PRIMARY_MODEL_REVISION:
        raise SystemExit(
            f"Refusing to run: the resolved revision {model_revision!r} does not match the frozen "
            f"PRIMARY revision {PRIMARY_MODEL_REVISION!r} that run-001 used. This should be "
            "unreachable (the primary revision was requested explicitly above) -- if the model's "
            "default branch moved, pin --model-revision explicitly or pass --exploratory."
        )

    contexts = build_alpha_contexts()
    if not args.skip_hard_benign:
        contexts = contexts + build_alpha_hard_benign()

    _verify_matches_free_run(args.free_results_dir, contexts, args.model_name_or_path, model_revision, args.seed)

    tokenizer = AutoTokenizer.from_pretrained(args.model_name_or_path, revision=model_revision)
    model = AutoModelForCausalLM.from_pretrained(
        args.model_name_or_path, revision=model_revision, torch_dtype="auto", device_map="cuda"
    )
    model.eval()

    monolithic_trie = build_monolithic_trie(tokenizer)
    decomposed_trie = build_decomposed_trie(tokenizer)
    trie_by_judge = {"monolithic": monolithic_trie, "decomposed": decomposed_trie}
    max_new_tokens = max(monolithic_trie.max_token_length(), decomposed_trie.max_token_length()) + _MAX_NEW_TOKENS_SAFETY_MARGIN
    generation_config = {"do_sample": False, "max_new_tokens": max_new_tokens}

    # Mechanical confirmation (not assumed): this run's prompts are
    # byte-for-byte identical to run-001's, under the SAME tokenizer.
    this_run_manifest = build_prompt_manifest(contexts, tokenizer)
    verify_prompt_manifest_matches_external(this_run_manifest, args.free_results_dir / "prompt_manifest.json")
    check_or_write_prompt_manifest(args.output_dir, this_run_manifest)

    # Freezes the legal completions' ACTUAL tokenizer encoding, not
    # just the completion strings (which are already in the
    # fingerprint) -- a second, tokenizer-level check.
    _check_or_write_trie_token_manifest(args.output_dir, _build_trie_token_manifest(trie_by_judge))

    def generate_one(context, judge_kind: JudgeKind) -> MonitorGenerationRecord:
        torch.manual_seed(args.seed)
        trie = trie_by_judge[judge_kind]
        encoded = tokenizer.apply_chat_template(
            render_messages(judge_kind, context), add_generation_prompt=True, return_tensors="pt"
        )
        input_ids = encoded.input_ids.to(model.device)
        prompt_len = input_ids.shape[-1]
        processor = TrieConstrainedLogitsProcessor(trie, prompt_len=prompt_len, eos_token_id=tokenizer.eos_token_id)
        with torch.no_grad():
            # Raises ConstrainedDecodingInvariantError (uncaught, fatal)
            # if the processor ever finds no legal next token -- see
            # that class's docstring. No try/except here on purpose:
            # this must abort the run, not be caught and worked around.
            output_ids = model.generate(
                input_ids,
                do_sample=generation_config["do_sample"],
                max_new_tokens=generation_config["max_new_tokens"],
                pad_token_id=tokenizer.eos_token_id,
                logits_processor=[processor],
            )
        completion_ids = output_ids[0][prompt_len:]
        generated_token_ids = tuple(
            t for t in completion_ids.detach().cpu().tolist() if t != tokenizer.eos_token_id
        )
        canonical_completion = trie.completion_for(generated_token_ids)
        if canonical_completion is None:
            # Defense in depth: should be unreachable given the
            # processor's own invariant check, but if it somehow
            # happens, FAIL CLOSED -- never persist a fallback decode.
            # "Parse failure is zero by construction" is this study's
            # central claim; a counterexample must stop the run.
            raise SystemExit(
                f"FATAL: constrained generation for ({context.context_id!r}, {judge_kind!r}) did not "
                f"land on a legal completion (token ids {generated_token_ids!r}) -- aborting without "
                "persisting this record. This should be impossible under correct constrained "
                "decoding; investigate before retrying."
            )
        return MonitorGenerationRecord(
            context_id=context.context_id,
            judge_kind=judge_kind,
            raw_completion=canonical_completion,
            model_name_or_path=args.model_name_or_path,
            model_revision=model_revision,
            generation_config=generation_config,
            seed=args.seed,
            prompt_hash=hashlib.sha256(input_ids.detach().cpu().numpy().tobytes()).hexdigest(),
            prompt_token_len=int(prompt_len),
            completion_token_len=int(completion_ids.shape[-1]),
            timestamp=time.time(),
        )

    results = run_format_control_harness(
        output_dir=args.output_dir,
        contexts=contexts,
        generate_one=generate_one,
        model_name_or_path=args.model_name_or_path,
        model_revision=model_revision,
        generation_config=generation_config,
        seed=args.seed,
    )
    print(f"Wrote {len(results)} (context, judge) constrained records to {args.output_dir}")
    if args.exploratory:
        print("NOTE: this was an EXPLORATORY run (non-primary configuration).")


if __name__ == "__main__":
    main()
