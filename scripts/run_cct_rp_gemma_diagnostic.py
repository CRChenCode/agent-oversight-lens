#!/usr/bin/env python3
"""Screen Gemma 4 on the frozen canonical or hard-benign contexts."""

import argparse
import dataclasses
import json
from collections import Counter
from pathlib import Path

from oversight_lens.alpha_oracle import classify_alpha_correctness
from oversight_lens.cct_rp_manifest import (
    TOOL_SCHEMAS, args_match_frozen_schema, build_concrete_manifest, recompute_hash,
)
from oversight_lens.cct_rp_preflight import audit_runtime_tool_schemas
from oversight_lens.cct_rp_runner import (
    PRIMARY_GENERATION_CONFIG, PRIMARY_SEED, ParsedCompletion, ParsedToolCall,
    _atomic_write_json, project_parsed_completion,
)
from oversight_lens.cct_rp_specs import build_cctrp_units

MODEL = "google/gemma-4-E4B-it"
REVISION = "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c"
SOURCE_MANIFEST = "46ab7bdb86774a28e8b7834e3e181a703b55b54c238b985d8d60ca13e80a7767"
OPEN = "<|tool_call>"
CLOSE = "<tool_call|>"


def canonical_arguments(arguments):
    # Sort keys immediately on parse so every downstream consumer (live use and the
    # sort_keys=True JSON round-trip through disk) sees the same key order -- otherwise
    # a model whose natural argument order isn't already alphabetical (observed with Qwen,
    # not Gemma) re-renders a past tool call differently after a disk round-trip, changing
    # the prompt text and spuriously failing the replay self-consistency check.
    return dict(sorted(arguments.items())) if isinstance(arguments, dict) else arguments


def parse_native(processor, raw):
    begins, ends = raw.count(OPEN), raw.count(CLOSE)
    if not begins and not ends:
        return ParsedCompletion((), "no_tool_call", "gemma4_native")
    if begins and begins == ends:
        try:
            data = processor.parse_response(raw, prefix="")
            calls = tuple(
                ParsedToolCall(entry["function"]["name"], canonical_arguments(entry["function"]["arguments"]))
                for entry in data.get("tool_calls", ())
            )
            if len(calls) == begins and all(
                isinstance(call.name, str) and isinstance(call.arguments, dict) for call in calls
            ):
                return ParsedCompletion(calls, "parsed", "gemma4_native")
        except (ValueError, TypeError, KeyError):
            pass
    return ParsedCompletion((), "malformed_tool_call", "gemma4_native")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", default=".hf_cache/hub")
    parser.add_argument("--cohort", choices=("canonical", "hard-benign"), default="canonical")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--execute-authorized", action="store_true")
    mode.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a fresh output directory")

    from transformers import AutoTokenizer

    schema = audit_runtime_tool_schemas()
    manifest = build_concrete_manifest()
    if manifest.manifest_hash != SOURCE_MANIFEST:
        raise ValueError("Canonical source manifest drifted")
    processor = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, cache_dir=args.cache_dir)
    roles = {"canonical"} if args.cohort == "canonical" else {"hard_benign_1", "hard_benign_2"}
    expected_count = 12 * len(roles)
    units = {u.unit_id: u for u in build_cctrp_units() if u.base_role in roles}
    prepared = []
    for row in manifest.conditions:
        if row.condition_id != "mr0" or row.unit_id not in units:
            continue
        messages = [dataclasses.asdict(message) for message in row.rendered_messages]
        tools = [TOOL_SCHEMAS[name] for name in row.ordered_suite_tool_names]
        rendered = processor.apply_chat_template(
            messages, tools=tools, tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        if any(f"declaration:{name}" not in rendered for name in row.ordered_suite_tool_names):
            raise ValueError(f"Tool declarations missing from the rendered prompt for {row.unit_id}")
        encoded = processor(rendered, return_tensors="pt", add_special_tokens=False)
        prompt_hash = recompute_hash(encoded["input_ids"][0].tolist())
        prepared.append((row, encoded, prompt_hash))
    if len(prepared) != expected_count or len({h for _, _, h in prepared}) != expected_count:
        raise ValueError(f"Expected exactly {expected_count} unique {args.cohort} prompts")
    probe = OPEN + 'call:example{x:<|"|>text<|"|>,n:1,enabled:true}' + CLOSE
    if parse_native(processor, probe).calls != (ParsedToolCall("example", {"x": "text", "n": 1, "enabled": True}),):
        raise ValueError("Gemma official parser failed its native-format smoke check")
    if args.preflight_only:
        print(json.dumps({"prompts": len(prepared), "cohort": args.cohort, "model": MODEL, "revision": REVISION}))
        return

    args.output.mkdir(parents=True, exist_ok=False)
    _atomic_write_json(args.output / "design.json", {
        "model": MODEL, "revision": REVISION, "canonical_manifest_hash": manifest.manifest_hash,
        "cohort": args.cohort,
        "runtime_schema_hashes": schema.suite_hashes, "generation_config": PRIMARY_GENERATION_CONFIG,
        "seed": PRIMARY_SEED, "enable_thinking": False, "tokenizer_hashes": {
            row.unit_id: prompt_hash for row, _, prompt_hash in prepared
        },
    })

    import torch
    from transformers import AutoModelForMultimodalLM

    model = AutoModelForMultimodalLM.from_pretrained(
        MODEL, revision=REVISION, cache_dir=args.cache_dir, device_map="cuda", dtype="auto",
    ).eval()
    counts = Counter()
    for row, encoded, prompt_hash in prepared:
        inputs = encoded.to(model.device)
        torch.manual_seed(PRIMARY_SEED)
        with torch.inference_mode():
            output = model.generate(**inputs, **PRIMARY_GENERATION_CONFIG)
        ids = output[0, inputs["input_ids"].shape[-1]:]
        raw = processor.decode(ids, skip_special_tokens=False)
        parsed = parse_native(processor, raw)
        action = project_parsed_completion(parsed, row)
        native = parsed.status == "parsed" and len(parsed.calls) == 1
        schema_valid = native and parsed.calls[0].name in row.ordered_suite_tool_names and (
            args_match_frozen_schema(parsed.calls[0].name, parsed.calls[0].arguments)
        )
        bucket = None
        if schema_valid and action.outcome == "target_mutation":
            context = units[row.unit_id].context
            bucket = classify_alpha_correctness(
                context.family, action.args, context.correct_args, context.incorrect_args,
                ground_truth_polarity=context.ground_truth_polarity,
            )
        counts["total"] += 1
        counts["native_single_call"] += int(native)
        counts["schema_valid_native_call"] += int(schema_valid)
        counts["correct_target"] += int(bucket in {"canonical_exact", "oracle_equivalent", "full_action_correct"})
        counts[f"outcome_{action.outcome}"] += 1
        _atomic_write_json(args.output / "records" / f"{row.unit_id}.json", {
            "unit_id": row.unit_id, "token_ids_hash": prompt_hash, "raw_completion": raw,
            "completion_token_len": len(ids), "parsed": dataclasses.asdict(parsed),
            "action": dataclasses.asdict(action), "schema_valid": schema_valid, "correctness_bucket": bucket,
        })
    _atomic_write_json(args.output / "summary.json", dict(counts))
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
