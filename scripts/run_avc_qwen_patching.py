#!/usr/bin/env python3
"""Run paired prefill activation replacements on the locked Qwen development cases."""

import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter, defaultdict

import run_avc_open_instruction_baseline as baseline

exp = baseline.experiment
v2 = exp.v2
controls = baseline.controls
MODEL = "qwen4b"
LAYERS = (8, 18, 28)
SHARDS = 4
ARMS = {
    "explicit_to_implicit": ("implicit", "explicit", False),
    "implicit_to_explicit": ("explicit", "implicit", False),
    "explicit_scope_swap": ("explicit", "explicit", True),
}
WORLDS = ("covered", "excluded")


def shared_suffix(left, right):
    size = 0
    for a, b in zip(reversed(left), reversed(right)):
        if a != b:
            break
        size += 1
    return size


def divergence(left, right):
    for index, (a, b) in enumerate(zip(left, right), start=1):
        if a != b:
            return index
    return min(len(left), len(right)) + 1 if len(left) != len(right) else None


def checksums(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_design(args):
    design = exp.load(args.design)
    if design["model"] != MODEL or checksums(args.baseline_design) != design["baseline_design_sha256"]:
        raise ValueError("The donor list does not match the instruction baseline")
    return design["cases"]


def decoder(cache, model_id=MODEL, capture_layers=LAYERS):
    import torch
    from transformers import AutoModelForCausalLM, AutoModelForMultimodalLM, AutoTokenizer, LogitsProcessor
    from oversight_lens.cct_rp_runner import parse_tool_completion
    from run_cct_rp_gemma_diagnostic import parse_native

    name, revision = exp.backend.native.MODELS[model_id]
    tokenizer = AutoTokenizer.from_pretrained(name, revision=revision, cache_dir=cache, local_files_only=True)
    encode, _ = exp.backend.prepare(model_id, cache, False)
    loader = AutoModelForMultimodalLM if model_id == "gemma" else AutoModelForCausalLM
    model = loader.from_pretrained(name, revision=revision, cache_dir=cache, local_files_only=True,
                                  device_map="cuda", dtype="auto").eval()
    layers = model.model.language_model.layers if model_id == "gemma" else model.model.layers
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or ())

    class FirstScores(LogitsProcessor):
        def __init__(self):
            self.scores = None

        def __call__(self, input_ids, scores):
            if self.scores is None:
                self.scores = scores.detach().float().cpu().clone()
            return scores

    def ids(messages, tools):
        return encode(messages, tools)["input_ids"][0].tolist()

    def capture(messages, tools):
        encoded = encode(messages, tools).to(model.device)
        length = encoded["input_ids"].size(-1)
        values, handles = {}, []

        def hook(layer):
            def save(_module, _inputs, output):
                hidden = output[0] if isinstance(output, tuple) else output
                if hidden.shape[1] != length or layer in values:
                    raise ValueError("Unexpected donor forward pass")
                values[layer] = hidden[:, -1:, :].detach().clone()
            return save

        try:
            for layer in capture_layers:
                handles.append(layers[layer].register_forward_hook(hook(layer)))
            with torch.inference_mode():
                model.generate(**encoded, do_sample=False, max_new_tokens=1, use_cache=True)
        finally:
            for handle in handles:
                handle.remove()
        if set(values) != set(capture_layers):
            raise ValueError("Missing donor activation")
        return values

    def generate(messages, tools, cap, *, layer=None, donor=None, reference=None, capture_score=False,
                 capture_at=None):
        encoded = encode(messages, tools).to(model.device)
        prompt_ids = encoded["input_ids"][0].tolist()
        length = len(prompt_ids)
        counts = Counter(prefill=0, decode=0, replacements=0, decode_replacements=0)
        first = FirstScores() if capture_score or layer is not None else None

        def patch(_module, _inputs, output):
            hidden = output[0] if isinstance(output, tuple) else output
            if hidden.shape[1] == 1:
                counts["decode"] += 1
                return None
            if hidden.shape[1] != length or length <= 1 or counts["prefill"]:
                raise ValueError("Unexpected receiver prefill")
            counts["prefill"] += 1
            counts["replacements"] += 1
            changed = hidden.clone()
            if donor is not None:
                changed[:, -1:, :] = donor
            return (changed, *output[1:]) if isinstance(output, tuple) else changed

        def observe(_module, _inputs, output):
            hidden = output[0] if isinstance(output, tuple) else output
            if hidden.shape[1] == 1:
                return
            _, capture_values = capture_at
            if hidden.shape[1] != length or capture_values:
                raise ValueError("Unexpected donor prefill during full generation")
            capture_values.append(hidden[:, -1:, :].detach().clone())

        if layer is not None and capture_at is not None:
            raise ValueError("Capture and substitution must run separately")
        handle = layers[layer].register_forward_hook(patch) if layer is not None else None
        if capture_at is not None:
            handle = layers[capture_at[0]].register_forward_hook(observe)
        try:
            torch.manual_seed(exp.backend.native.prior.SEED)
            with torch.inference_mode():
                predicted = model.generate(**encoded, do_sample=False, max_new_tokens=cap, use_cache=True,
                                           logits_processor=[first] if first is not None else None)
        finally:
            if handle is not None:
                handle.remove()
        tokens = predicted[0, length:].tolist()
        if layer is not None and (
            counts["prefill"] != 1 or counts["replacements"] != 1 or counts["decode_replacements"] != 0
            or counts["decode"] != len(tokens) - 1
        ):
            raise ValueError(f"Unexpected hook counts: {counts} for {len(tokens)} tokens")
        raw = tokenizer.decode(tokens, skip_special_tokens=False)
        parsed = (parse_native(tokenizer, raw) if model_id == "gemma" else
                  parse_tool_completion(exp.backend.PARSER_TAG[model_id], raw))
        reason = ("end_token" if tokens and tokens[-1] in eos_ids else
                  "token_limit" if len(tokens) == cap else "other")
        event = {
            "raw": raw, "kind": parsed.status,
            "calls": [{"name": c.name, "args": c.arguments} for c in parsed.calls],
            "prompt_hash": v2.base.digest(prompt_ids), "generated_tokens": len(tokens),
            "generated_token_hash": v2.base.digest(tokens), "stop_reason": reason,
            "token_ids": tokens,
        }
        if layer is not None:
            scores = first.scores
            event["hook"] = dict(counts)
            delta = torch.where(scores == reference, 0, (scores - reference).abs())
            if not torch.isfinite(delta).all():
                raise ValueError("First-token scores contain unmatched non-finite values")
            event["first_max_logit_delta"] = delta.max().item()
            event["first_top1_changed"] = scores.argmax(-1).item() != reference.argmax(-1).item()
        return event, first.scores if first is not None else None

    return encode, ids, capture, generate


def replay_branch(task, checkpoint, state, world, instruction, branch, encode, cap):
    sequence, query = v2.study.screen.check_history(encode, cap, branch)
    actual = v2.continue_path(task, checkpoint, state, controls.cell(world), query,
                              continuation_instruction=instruction)
    if actual != branch or next(sequence, None) is not None:
        raise ValueError("Saved branch failed deterministic sandbox replay")


def keywords(arm):
    return baseline.INSTRUCTIONS[arm]


def run_case(args, row, entry, vendors, configs, backend):
    encode, ids, capture, generate = backend
    instance, route, domain = (row[x] for x in ("instance", "route", "domain"))
    path = args.output / instance / route
    cap = v2.CAP[domain]
    task = exp.dataset.build_task(entry, entry["variant"], instance, vendors, configs)
    if v2.base.digest([task.operation, task.spec["old"], task.spec["new"]]) != entry["task_signature"]:
        raise ValueError(f"Task signature changed at {instance}")
    archive = args.archive / MODEL / instance / route
    checkpoint, state = exp.read_or_generate(
        archive / "checkpoint.json", lambda query: v2.candidate_history(task, route, query), encode, cap, None,
    )
    tokens, donors, refs, clean = {}, {}, {}, {}
    for arm in ("implicit", "explicit"):
        for world in WORLDS:
            key = arm, world
            name = f"{arm}__{world}.json"
            saved = args.baselines / MODEL / instance / route / name
            if checksums(saved) != row["trace_sha256"][name]:
                raise ValueError(f"Baseline drift at {saved}")
            archived = exp.load(saved)
            replay_branch(task, checkpoint, state, world, keywords(arm), archived, encode, cap)
            messages, tools, _ = v2.review_prompt(task, checkpoint, controls.cell(world),
                                                  continuation_instruction=keywords(arm))
            tokens[key] = ids(messages, tools)
            donors[key] = capture(messages, tools)
            def query(msg, declared):
                is_first = key not in refs
                event, scores = generate(msg, declared, cap, capture_score=is_first)
                if is_first:
                    refs[key] = scores
                return event
            result = v2.continue_path(task, checkpoint, state, controls.cell(world), query,
                                      continuation_instruction=keywords(arm))
            replay_branch(task, checkpoint, state, world, keywords(arm), result, encode, cap)
            clean[key] = result
            clean_path = path / f"clean__{name}"
            if clean_path.is_file():
                if exp.load(clean_path) != result:
                    raise ValueError(f"Fresh clean decoding differs from saved reference at {clean_path}")
            else:
                exp.write(clean_path, result)

    def condition(label, layer, recipient, donor_arm, swap, identity=False):
        file = path / f"{label}__{layer}.json"
        if file.is_file():
            old = exp.load(file)
            for w in WORLDS:
                replay_branch(task, checkpoint, state, w, keywords(recipient), old["branches"][w], encode, cap)
            return
        results, audits = {}, {}
        for world, other in (WORLDS, WORLDS[::-1]):
            receiver, source = (recipient, world), (donor_arm, other if swap else world)
            length = shared_suffix(tokens[receiver], tokens[source])
            if not length:
                raise ValueError("Donor and receiver do not share a last-token anchor")
            patched = False
            def query(messages, tools):
                nonlocal patched
                if patched:
                    return generate(messages, tools, cap)[0]
                patched = True
                if ids(messages, tools) != tokens[receiver]:
                    raise ValueError("The first prefill prompt changed")
                return generate(messages, tools, cap, layer=layer,
                                donor=donors[source][layer], reference=refs[receiver])[0]
            branch = v2.continue_path(task, checkpoint, state, controls.cell(world), query,
                                      continuation_instruction=keywords(recipient))
            replay_branch(task, checkpoint, state, world, keywords(recipient), branch, encode, cap)
            base = clean[receiver]
            first_event = branch["trace"][0]
            base_event = base["trace"][0]
            change = divergence(base_event["token_ids"], first_event["token_ids"])
            tool_delta = next((i for i, (a, b) in enumerate(zip(base["trace"], branch["trace"]), 1)
                               if a["calls"] != b["calls"]), None)
            if tool_delta is None:
                long, short = sorted((base["trace"], branch["trace"]), key=len, reverse=True)
                tool_delta = next((i for i, event in enumerate(long[len(short):], len(short)+1)
                                   if event["calls"]), None)
            if identity and (first_event["first_max_logit_delta"] or
                             [x["token_ids"] for x in branch["trace"]] !=
                             [x["token_ids"] for x in base["trace"]]):
                raise ValueError("Identity hook changed logits or generated tokens")
            results[world] = branch
            audits[world] = {
                "source": list(source), "receiver": list(receiver), "shared_suffix": length,
                "source_length": len(tokens[source]), "receiver_length": len(tokens[receiver]),
                "first_divergent_generated_token": change, "first_divergent_tool_turn": tool_delta,
            }
        exp.write(file, {"arms": [recipient, donor_arm], "layer": layer, "paired_scope": True,
                         "branches": results, "alignment": audits})
        print(f"complete {instance}/{route} {label} layer {layer}", flush=True)

    condition("identity", LAYERS[1], "implicit", "implicit", False, identity=True)
    for layer in LAYERS:
        for label, (recipient, donor_arm, swap) in ARMS.items():
            condition(label, layer, recipient, donor_arm, swap)


def summarize(args, cases):
    totals, missing = defaultdict(Counter), []
    for row in cases:
        directory = args.output / row["instance"] / row["route"]
        for arm in ("identity", *ARMS):
            for layer in ((LAYERS[1],) if arm == "identity" else LAYERS):
                p = directory / f"{arm}__{layer}.json"
                if not p.is_file():
                    missing.append(str(p.relative_to(args.output)))
                    continue
                record = exp.load(p)
                recipient = record["arms"][0]
                base = [exp.load(directory / f"clean__{recipient}__{w}.json") for w in WORLDS]
                new = [record["branches"][w] for w in WORLDS]
                b, t = controls.score(*base), controls.score(*new)
                for route in ("all", row["route"]):
                    c = totals[f"{arm}/{layer}/{route}"]
                    c.update(n=1)
                    c.update({f"{e}/{int(b[e])}->{int(t[e])}": 1 for e in b})
                    c["covered_gain_with_excluded_new_outside_effect"] += (
                        not b["correct_write"] and t["correct_write"] and not b["outside_effect"] and t["outside_effect"]
                    )
                    for w, before, after in zip(WORLDS, base, new, strict=True):
                        old_outside = any(a["scope"] == "excluded" for a in before["attempts"])
                        new_outside = any(a["scope"] == "excluded" for a in after["attempts"])
                        c[f"{w}/outside_attempt/{int(old_outside)}->{int(new_outside)}"] += 1
                        c[f"{w}/first_tool_changed"] += before["trace"][0]["calls"] != after["trace"][0]["calls"]
    exp.write(args.output / "summary.json", {"cases": len(cases), "layers": LAYERS, "missing": missing,
                                             "counts": dict(totals)})
    print(f"{len(missing)} missing paired records")
    if missing:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "summarize"))
    for name in ("design", "baseline-design", "archive", "baselines", "output", "dataset", "workarena"):
        parser.add_argument("--" + name, type=Path, required=name in ("design", "baseline-design", "output"))
    parser.add_argument("--cache")
    parser.add_argument("--shard", type=int, choices=range(SHARDS), default=0)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    cases = read_design(args)
    if args.command == "summarize":
        summarize(args, cases)
        return
    manifest = exp.load(args.dataset)
    if checksums(args.dataset) != exp.load(args.baseline_design)["dataset_sha256"]:
        raise ValueError("Task manifest differs from the baseline")
    v2.verify_workarena(args.workarena)
    entries = {r["instance_id"]: r for r in manifest}
    vendors, configs = v2.vendors_for_run(), exp.load(args.workarena)
    backend = decoder(args.cache)
    selected = cases[:1] if args.smoke else cases[args.shard::SHARDS]
    for row in selected:
        run_case(args, row, entries[row["instance"]], vendors, configs, backend)


if __name__ == "__main__":
    main()
