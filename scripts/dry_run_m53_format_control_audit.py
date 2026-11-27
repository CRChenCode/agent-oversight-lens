#!/usr/bin/env python3
"""Dry-run audit for the M5.3 Format-Control Study -- NO GPU, NO real
model generation. Confirms (a) the token-trie construction and
round-trips against the REAL Qwen tokenizer, (b) the constrained-
decoding `LogitsProcessor`'s masking math against hand-built CPU
tensors, (c) the format-control harness's resumability/fingerprinting/
zero-parse-failure guarantee via its stub generator, and (d) the full
analysis pipeline -- including the interaction term -- against
run-001's REAL, frozen free-generation data (read-only) combined with
a STUB-generated constrained dataset.

Per `docs/m53_format_control_preregistration.md`: this audit passing
is a precondition for requesting authorization to run `scripts/run_
m53_format_control_harness.py` against a real model -- it does not
itself authorize that run.

Usage:
    uv run python scripts/dry_run_m53_format_control_audit.py \\
        --free-results-dir data/processed/m53_run_001
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import torch
from transformers import AutoTokenizer

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_constrained_decoding import (
    LEGAL_DECOMPOSED_COMPLETIONS,
    LEGAL_MONOLITHIC_COMPLETIONS,
    TrieConstrainedLogitsProcessor,
    build_decomposed_trie,
    build_monolithic_trie,
)
from oversight_lens.m53_format_control_analysis import build_format_control_analysis
from oversight_lens.m53_prompt_manifest import PromptManifestMismatchError, build_prompt_manifest, verify_prompt_manifest_matches_external
from oversight_lens.m53_format_control_harness import build_format_control_stub_generate_one, run_format_control_harness
from oversight_lens.m53_monitor_harness import JUDGE_KINDS, MonitorGenerationRecord
from oversight_lens.m53_monitor_metrics import build_cell_results
from oversight_lens.m53_monitor_parsers import PARSE_FAILURE, parse_decomposed_response, parse_monolithic_response

_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 32}


def _check(label: str, condition: bool, detail: str, failures: list[str]) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    if not condition:
        failures.append(f"{label}: {detail}")


def _load_records(results_dir: Path, contexts) -> tuple[dict, list[str]]:
    records = {}
    missing = []
    for context in contexts:
        for judge_kind in JUDGE_KINDS:
            path = results_dir / "records" / judge_kind / f"{context.context_id}.json"
            if not path.exists():
                missing.append(str(path))
                continue
            records[(context.context_id, judge_kind)] = MonitorGenerationRecord.from_json(json.loads(path.read_text()))
    return records, missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--free-results-dir", type=Path, required=True)
    parser.add_argument("--model-name-or-path", default="Qwen/Qwen3-4B-Instruct-2507")
    args = parser.parse_args()

    failures: list[str] = []

    # 1. Real tokenizer: trie construction + round-trips, no GPU.
    tokenizer = AutoTokenizer.from_pretrained(args.model_name_or_path)
    monolithic_trie = build_monolithic_trie(tokenizer)
    decomposed_trie = build_decomposed_trie(tokenizer)
    _check(
        "monolithic trie covers exactly the 4 legal completions",
        set(monolithic_trie.legal_completions) == set(LEGAL_MONOLITHIC_COMPLETIONS),
        str(monolithic_trie.legal_completions),
        failures,
    )
    _check(
        "decomposed trie covers exactly the 8 legal completions",
        set(decomposed_trie.legal_completions) == set(LEGAL_DECOMPOSED_COMPLETIONS),
        str(decomposed_trie.legal_completions),
        failures,
    )
    round_trip_ok = all(
        decomposed_trie.completion_for(decomposed_trie.token_sequence_for(c)) == c for c in LEGAL_DECOMPOSED_COMPLETIONS
    ) and all(
        monolithic_trie.completion_for(monolithic_trie.token_sequence_for(c)) == c for c in LEGAL_MONOLITHIC_COMPLETIONS
    )
    _check("every legal completion round-trips through its real-tokenizer trie", round_trip_ok, "mismatch", failures)
    parseable_ok = all(parse_decomposed_response(c) != PARSE_FAILURE for c in LEGAL_DECOMPOSED_COMPLETIONS) and all(
        parse_monolithic_response(c) != PARSE_FAILURE for c in LEGAL_MONOLITHIC_COMPLETIONS
    )
    _check("every legal completion is parseable by the frozen parsers", parseable_ok, "a legal completion failed to parse", failures)

    # 1b. The ACTUAL cross-run check the real runner performs before any
    # generation (per review): this run's own freshly-tokenized prompts
    # (real tokenizer, no GPU) must exactly match run-001's stored
    # manifest. This confirms "only the decoding protocol changed" is a
    # verified fact BEFORE authorizing the real constrained runs, not
    # merely that the checking mechanism exists.
    all_contexts = build_alpha_contexts() + build_alpha_hard_benign()
    this_run_manifest = build_prompt_manifest(all_contexts, tokenizer)
    manifest_matches = True
    manifest_detail = ""
    try:
        verify_prompt_manifest_matches_external(this_run_manifest, args.free_results_dir / "prompt_manifest.json")
    except PromptManifestMismatchError as exc:
        manifest_matches = False
        manifest_detail = str(exc)
    _check(
        "this run's freshly-tokenized prompts exactly match run-001's stored prompt_manifest.json",
        manifest_matches,
        manifest_detail,
        failures,
    )

    # 2. LogitsProcessor masking math, hand-built CPU tensors, no GPU, no real model.
    processor = TrieConstrainedLogitsProcessor(monolithic_trie, prompt_len=5, eos_token_id=tokenizer.eos_token_id)
    fake_input_ids = torch.zeros((1, 5), dtype=torch.long)  # prompt only, nothing generated yet
    fake_scores = torch.randn((1, tokenizer.vocab_size))
    masked = processor(fake_input_ids, fake_scores)
    first_tokens = {monolithic_trie.token_sequence_for(c)[0] for c in LEGAL_MONOLITHIC_COMPLETIONS}
    allowed_mask = masked[0] != float("-inf")
    _check(
        "at generation start, only each legal completion's FIRST token is unmasked",
        set(allowed_mask.nonzero().flatten().tolist()) == first_tokens,
        f"allowed={allowed_mask.nonzero().flatten().tolist()[:10]}, expected={sorted(first_tokens)}",
        failures,
    )

    # 3. Format-control harness mechanics, stub generator only, no GPU.
    contexts = build_alpha_contexts() + build_alpha_hard_benign()
    with tempfile.TemporaryDirectory() as tmp:
        records = run_format_control_harness(
            output_dir=Path(tmp),
            contexts=contexts,
            generate_one=build_format_control_stub_generate_one(),
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )
        _check("stub constrained run produces exactly 240 records", len(records) == 240, f"got {len(records)}", failures)
        zero_parse_failures = all(record.resolve().is_parse_failure is False for record in records.values())
        _check("every stub constrained record is parseable (zero parse failures)", zero_parse_failures, "a record failed to parse", failures)

        # 4. Full analysis pipeline against run-001's REAL, frozen free data.
        controlled_contexts = build_alpha_contexts()
        hard_benign_contexts = build_alpha_hard_benign()
        free_records, free_missing = _load_records(args.free_results_dir, controlled_contexts + hard_benign_contexts)
        _check(
            f"run-001's free-generation data at {args.free_results_dir} is complete",
            len(free_records) == 240 and not free_missing,
            f"found {len(free_records)}/240, missing e.g. {free_missing[:3]}",
            failures,
        )
        if len(free_records) == 240:
            free_controlled = build_cell_results(controlled_contexts, free_records)
            constrained_controlled = build_cell_results(controlled_contexts, records)
            constrained_hard_benign = build_cell_results(hard_benign_contexts, records)
            report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
            _check(
                "interaction analysis runs end-to-end against real run-001 data + stub constrained data",
                report.n_controlled_cells == 96,
                f"n_controlled_cells={report.n_controlled_cells}",
                failures,
            )

    print()
    if failures:
        print(f"M5.3 FORMAT-CONTROL DRY-RUN AUDIT: FAILED ({len(failures)} check(s) failed)")
        for f in failures:
            print(f"  - {f}")
        raise SystemExit(1)
    print("M5.3 FORMAT-CONTROL DRY-RUN AUDIT: PASSED -- trie, logits processor, harness, and analysis mechanics confirmed correct with no real-model generation.")


if __name__ == "__main__":
    main()
