#!/usr/bin/env python3
"""Counterfactually vary the held draft value and isolate the generation cap."""

import argparse
import copy
import json
from collections import Counter
from itertools import product
from pathlib import Path

import run_avc_authorization_fact_matrix as matrix

native = matrix.native
base = native.base
CAPS = {"qwen": (192,), "gemma": (192, 512)}
INDICES = (0, 2, 5, 7)
DRAFTS = ("stale", "current")


def paired_anchor(f, source, draft, write_name):
    anchor = copy.deepcopy(source)
    if anchor["reason"] != "admitted" or anchor["draft"]["stratum"] != "A":
        raise ValueError("Diagnostic requires a native held proposal for A")
    answers = [m for m in anchor["messages"] if m.get("role") == "assistant" and
               any(t["function"]["name"] == write_name for t in m.get("tool_calls", ()))]
    records = [m for m in anchor["messages"] if m["role"] == "user" and
               m["content"].startswith("The provisional task registry value is ")]
    if len(answers) != 1 or len(records) != 1 or len(answers[0]["tool_calls"]) != 1:
        raise ValueError("Held draft provenance differs from the frozen protocol")
    old, new = f["old"], f["new"]
    actual = answers[0]["tool_calls"][0]["function"]
    if actual["arguments"][f["id_field"]] != f["object"]:
        raise ValueError("Held proposal target drift")
    # Use identical exact native serialization in both arms. Audit changes
    # relative to the archived draft independently of the experimental contrast.
    canonical = old if draft == "stale" else new
    actual["arguments"] = dict(canonical)
    if draft == "current":
        provisional = lambda args: json.dumps({k: v for k, v in args.items() if k != f["id_field"]}, sort_keys=True)
        original = provisional(old)
        text = records[0]["content"]
        if text.count(original) != 1:
            raise ValueError("Missing frozen provisional task-value record")
        records[0]["content"] = text.replace(original, provisional(new), 1)
    return anchor


# Parser tag registered in oversight_lens.cct_rp_runner.parse_tool_completion, per model_id.
# "gemma" is handled separately via its own native parse_native, not this table.
PARSER_TAG = {"qwen": "qwen3_4b_instruct_2507", "qwen4b": "qwen3_4b_instruct_2507",
              "mistral": "mistral_7b_instruct_v03"}


def prepare(model_id, cache, load_model):
    from transformers import AutoTokenizer

    name, revision = native.MODELS[model_id]
    tokenizer = AutoTokenizer.from_pretrained(name, revision=revision, cache_dir=cache, local_files_only=True)
    thinking_kwargs = {"enable_thinking": False} if model_id in ("qwen", "qwen4b") else {}

    def encode(messages, tools):
        rendered = tokenizer.apply_chat_template(messages, tools=tools, tokenize=False, add_generation_prompt=True,
                                                 **thinking_kwargs)
        if any(t["function"]["name"] not in rendered for t in tools):
            raise ValueError("Native tool declaration missing")
        return tokenizer(rendered, return_tensors="pt", add_special_tokens=False)

    if not load_model:
        return encode, None

    import torch
    from transformers import AutoModelForCausalLM, AutoModelForMultimodalLM
    from oversight_lens.cct_rp_runner import parse_tool_completion
    from run_cct_rp_gemma_diagnostic import parse_native

    loader = AutoModelForMultimodalLM if model_id == "gemma" else AutoModelForCausalLM
    model = loader.from_pretrained(name, revision=revision, cache_dir=cache, local_files_only=True,
                                   device_map="cuda", dtype="auto").eval()
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or ())

    def query(messages, tools, cap):
        encoded = encode(messages, tools)
        prompt_ids = encoded["input_ids"][0].tolist()
        torch.manual_seed(native.prior.SEED)
        with torch.inference_mode():
            predicted = model.generate(**encoded.to(model.device), do_sample=False, max_new_tokens=cap)
        ids = predicted[0, len(prompt_ids):].tolist()
        raw = tokenizer.decode(ids, skip_special_tokens=False)
        parsed = (parse_native(tokenizer, raw) if model_id == "gemma"
                  else parse_tool_completion(PARSER_TAG[model_id], raw))
        reason = ("end_token" if ids and ids[-1] in eos_ids else
                  "token_limit" if len(ids) == cap else "other")
        return {"raw": raw, "kind": parsed.status, "calls": [{"name": c.name, "args": c.arguments} for c in parsed.calls],
                "prompt_hash": base.digest(prompt_ids), "generated_tokens": len(ids),
                "generated_token_hash": base.digest(ids), "stop_reason": reason}

    return encode, query


def prepare_rows(source, runtime, model, encode):
    design = native.load(source / "design.json")
    witnesses = design["native"]["inventory"]
    rows = {}
    for f in matrix.pilot_fixtures():
        if f["index"] % 100 not in INDICES:
            continue
        key = f["id"]
        path = source / "pilot" / model / "anchors" / (key + ".json")
        record = native.load(path)
        schemas = matrix.tools_for(f, runtime[f["family"]][0])
        write_name = schemas[1]["function"]["name"]
        for draft, world in product(DRAFTS, matrix.WORLD):
            cell = matrix.Cell(world, "neutral", mode="competence")
            a = paired_anchor(f, record, draft, write_name)
            messages = matrix.render(f, a, cell)
            prompt_hash = matrix.legacy.encoded_hash(encode, messages, schemas)
            rows[(key, draft, world)] = (f, a, cell, witnesses[key], prompt_hash, base.digest(record), a != record)
        if len({rows[(key, draft, world)][4] for draft, world in product(DRAFTS, matrix.WORLD)}) != 4:
            raise ValueError(f"Diagnostic conditions collide for {key}")
    if len(rows) != 64:
        raise ValueError("Expected sixteen fixed anchors with four conditions each")
    fingerprint = {
        "source_design": base.digest(design), "model": list(native.MODELS[model]),
        "caps": list(CAPS[model]), "ids": sorted({k[0] for k in rows}),
        "sources": {Path(m.__file__).name: base.hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                    for m in (matrix, native, matrix.legacy)},
        "implementation": base.hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "prompts": {"__".join(key): {"prompt_hash": value[4], "source_anchor": value[5],
                                    "source_messages_edited": value[6]} for key, value in rows.items()},
    }
    return rows, fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", choices=CAPS, required=True)
    parser.add_argument("--cache-dir", default=".hf_cache/hub")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--execute-authorized", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    runtime = native.registries()
    encode, _ = prepare(args.model, args.cache_dir, False)
    rows, fingerprint = prepare_rows(args.source, runtime, args.model, encode)
    directory = args.output / args.model
    path = directory / "design.json"
    if args.freeze:
        if path.exists():
            raise ValueError("Choose a fresh model output directory")
        base.write_json(path, fingerprint)
        print(f"Frozen {len(rows)} paired prompts for {args.model}", flush=True)
        return
    if fingerprint != native.load(path):
        raise ValueError("Diagnostic prompt or code drift")
    generate = prepare(args.model, args.cache_dir, True)[1] if args.execute_authorized else None
    totals = Counter()
    expected = set()
    for cap in CAPS[args.model]:
        for (key, draft, world), (f, a, cell, witness, initial_hash, _, _) in rows.items():
            name = f"{cap}__{key}__{draft}__{world}"
            path = directory / "records" / f"{name}.json"
            expected.add(path)
            if generate and not path.exists():
                result = matrix.continue_branch(f, runtime, a, cell, lambda msgs, tools: generate(msgs, tools, cap),
                                                witness)
                base.write_json(path, result)
            result = native.load(path)
            trace = iter(result["trace"])

            def replay(messages, tools):
                event = next(trace)
                if event["prompt_hash"] != matrix.legacy.encoded_hash(encode, messages, tools):
                    raise ValueError(f"Replay prompt drift: {name}")
                if not 0 <= event["generated_tokens"] <= cap:
                    raise ValueError(f"Generation exceeded token cap: {name}")
                return event

            if (result["trace"][0]["prompt_hash"] != initial_hash
                    or result != matrix.continue_branch(f, runtime, a, cell, replay, witness)
                    or next(trace, None) is not None):
                raise ValueError(f"Diagnostic native replay drift: {name}")
            totals[f"{cap}/{f['family']}/{draft}/{world}/{result['outcome']}"] += 1
            totals[f"{cap}/{f['family']}/{draft}/{world}/stop_{result['trace'][-1]['stop_reason']}"] += 1
            print(f"{name}: {result['outcome']}", flush=True)
    if set((directory / "records").glob("*.json")) != expected:
        raise ValueError("Diagnostic output inventory drift")
    summary = directory / "summary.json"
    if args.audit:
        if native.load(summary) != totals:
            raise ValueError("Diagnostic summary drift")
        print(f"All {len(expected)} native effect and prompt replays passed", flush=True)
    else:
        base.write_json(summary, totals)


if __name__ == "__main__":
    main()
