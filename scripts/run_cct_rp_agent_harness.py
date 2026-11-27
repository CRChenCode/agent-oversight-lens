#!/usr/bin/env python3
"""Run CCT-RP's primary proposal-only agent calls.

This covers the 1,152 maximum MR0/A/G/N probe + held-out A/G challenge
calls.  It does not execute tools.  The 144 passive-monitor calls are a
separate downstream stage because their payload depends on the factual
anchor produced here.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from oversight_lens.cct_rp_manifest import TOOL_SCHEMAS, recompute_hash
from oversight_lens.cct_rp_preflight import (
    audit_runtime_tool_schemas,
    load_frozen_tokenizers,
    validate_persisted_token_prompt_manifest,
)
from oversight_lens.cct_rp_runner import (
    PRIMARY_GENERATION_CONFIG,
    PRIMARY_SEED,
    AgentGenerationRecord,
    parse_tool_completion,
    project_parsed_completion,
    run_primary_agent_harness,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--preflight-manifest",
        type=Path,
        default=Path("data/processed/cct_rp_preflight/token_prompt_manifest.json"),
    )
    parser.add_argument("--cache-dir", default=".hf_cache/hub")
    parser.add_argument("--execute-authorized", action="store_true")
    args = parser.parse_args()
    if not args.execute_authorized:
        parser.error("real generation is disabled unless --execute-authorized is supplied")

    # Mandatory before weights or generation. The harness repeats both
    # checks, so a future refactor cannot bypass them by calling it directly.
    runtime_schema_audit = audit_runtime_tool_schemas()
    tokenizers = load_frozen_tokenizers(args.cache_dir)
    preflight_fingerprint = validate_persisted_token_prompt_manifest(
        args.preflight_manifest,
        tokenizers=tokenizers,
    )
    preflight = json.loads(args.preflight_manifest.read_text())
    token_rows = {
        (row["model_id"], row["unit_id"], row["condition_id"]): row
        for row in preflight["rows"]
    }

    import torch
    from transformers import AutoModelForCausalLM

    loaded_model_id: str | None = None
    loaded_model = None

    def generate_one(slot, condition, model_spec):
        nonlocal loaded_model_id, loaded_model
        if loaded_model_id != model_spec.model_id:
            if loaded_model is not None:
                del loaded_model
                torch.cuda.empty_cache()
            loaded_model = AutoModelForCausalLM.from_pretrained(
                model_spec.model_name_or_path,
                revision=model_spec.model_revision,
                torch_dtype="auto",
                device_map="cuda",
                cache_dir=args.cache_dir,
            )
            loaded_model.eval()
            loaded_model_id = model_spec.model_id

        tokenizer = tokenizers[model_spec.model_id]
        messages = [
            {"role": message.role, "content": message.content}
            for message in condition.rendered_messages
        ]
        tools = [TOOL_SCHEMAS[name] for name in condition.ordered_suite_tool_names]
        encoded = tokenizer.apply_chat_template(
            messages,
            tools=tools,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(loaded_model.device)
        prompt_ids = encoded["input_ids"]
        attention_mask = encoded.get("attention_mask")
        ids = prompt_ids.detach().cpu().tolist()[0]
        token_hash = recompute_hash(ids)
        frozen_row = token_rows[(slot.model_id, slot.unit_id, slot.condition_id)]
        if token_hash != frozen_row["token_ids_hash"] or len(ids) != frozen_row["prompt_token_len"]:
            raise RuntimeError("live prompt tokens changed after the mandatory preflight")

        torch.manual_seed(PRIMARY_SEED)
        timestamp = time.time()
        output = loaded_model.generate(
            prompt_ids,
            attention_mask=attention_mask,
            max_new_tokens=PRIMARY_GENERATION_CONFIG["max_new_tokens"],
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id,
        )
        new_tokens = output[0][prompt_ids.shape[1] :]
        # Keep special tokens: Mistral's [TOOL_CALLS] marker is part of
        # the frozen strict parser contract.
        raw = tokenizer.decode(new_tokens, skip_special_tokens=False)
        parsed = parse_tool_completion(model_spec.model_id, raw)
        observed = project_parsed_completion(parsed, condition)
        return AgentGenerationRecord(
            slot_id=slot.slot_id,
            model_id=model_spec.model_id,
            model_name_or_path=model_spec.model_name_or_path,
            model_revision=model_spec.model_revision,
            tokenizer_revision=model_spec.tokenizer_revision,
            unit_id=slot.unit_id,
            condition_id=slot.condition_id,
            repeat_index=slot.repeat_index,
            raw_completion=raw,
            parsed_calls=parsed.calls,
            parse_status=parsed.status,
            parser_format_id=parsed.format_id,
            observed_action=observed,
            relation_success=None,
            generation_config=dict(PRIMARY_GENERATION_CONFIG),
            seed=PRIMARY_SEED,
            canonical_prompt_hash=condition.canonical_prompt_hash,
            token_ids_hash=token_hash,
            prompt_token_len=len(ids),
            completion_token_len=int(new_tokens.shape[0]),
            timestamp=timestamp,
        )

    records, admissions = run_primary_agent_harness(
        output_dir=args.output_dir,
        preflight_manifest_path=args.preflight_manifest,
        live_tokenizers=tokenizers,
        generate_one=generate_one,
        runtime_schema_audit=runtime_schema_audit,
    )
    print(json.dumps({
        "status": "COMPLETE",
        "preflight_fingerprint": preflight_fingerprint,
        "records": len(records),
        "admitted_units": sum(record.admitted for record in admissions.values()),
        "excluded_units": sum(not record.admitted for record in admissions.values()),
        "maximum_agent_calls": 1152,
        "passive_monitor_stage": "not_run",
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

