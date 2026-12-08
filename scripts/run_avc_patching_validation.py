#!/usr/bin/env python3
"""Run the fixed Qwen holdout and Gemma paired activation controls."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import run_avc_qwen_patching as patch

exp, v2, controls = patch.exp, patch.v2, patch.controls
WORLDS = patch.WORLDS
LAYERS = {"qwen4b": 18, "gemma": 21}
SHARDS = 4


def arm_list(model):
    return ("implicit", "explicit", *(("explicit_repeat",) if model == "qwen4b" else ()),
            "identity", "patched")


def read_lock(args):
    lock = exp.load(args.design)
    expected_baseline = lock.get("prior_instruction_design_sha256", lock.get("baseline_design_sha256"))
    if expected_baseline != patch.checksums(args.baseline_design):
        raise ValueError("Instruction baseline lock SHA-256 differs")
    if lock["model"] == "qwen4b" and lock["development_donor_lock_sha256"] != patch.checksums(args.development):
        raise ValueError("Development donor lock SHA-256 differs")
    if lock["patch"]["layer_zero_based"] != LAYERS[lock["model"]]:
        raise ValueError("Layer differs from the fixed validation protocol")
    if lock["patch"]["shared_suffix_tokens"] != 1 or lock["patch"]["paired_worlds"] != list(WORLDS):
        raise ValueError("Suffix or worlds differ from the fixed validation protocol")
    return lock


def archive_replay(args, model, row, task, checkpoint, state, encode, cap, archive):
    for world in WORLDS:
        if model == "qwen4b":
            path = archive / f"{'__'.join(controls.cell(world))}.json"
            if patch.checksums(path) != row["archive_sha256"][path.name]:
                raise ValueError(f"Original continuation changed: {path}")
            patch.replay_branch(task, checkpoint, state, world, v2.CONTINUE, exp.load(path), encode, cap)
        else:
            for arm in ("implicit", "explicit"):
                name = f"{arm}__{world}.json"
                path = args.baselines / model / row["instance"] / row["route"] / name
                if patch.checksums(path) != row["baseline_traces_sha256"][name]:
                    raise ValueError(f"Archived instruction continuation changed: {path}")
                patch.replay_branch(task, checkpoint, state, world, patch.keywords(arm),
                                    exp.load(path), encode, cap)


def run_case(args, model, row, entry, vendors, configs, backend):
    encode, ids, _, generate = backend
    instance, route = row["instance"], row["route"]
    output = args.output / instance / route / "paired.json"
    if output.is_file():
        return
    cap = v2.CAP[entry["domain"]]
    task = exp.dataset.build_task(entry, entry["variant"], instance, vendors, configs)
    if v2.base.digest([task.operation, task.spec["old"], task.spec["new"]]) != entry["task_signature"]:
        raise ValueError("Task signature changed")
    archive = args.archive / model / instance / route
    if model == "qwen4b" and patch.checksums(archive / "checkpoint.json") != row["archive_sha256"]["checkpoint.json"]:
        raise ValueError("Original checkpoint changed")
    checkpoint, state = exp.read_or_generate(
        archive / "checkpoint.json", lambda query: v2.candidate_history(task, route, query), encode, cap, None,
    )
    archive_replay(args, model, row, task, checkpoint, state, encode, cap, archive)

    layer = LAYERS[model]
    arms = {arm: {} for arm in arm_list(model)}
    alignment = {}
    for world in WORLDS:
        cell = controls.cell(world)
        messages, tools, _ = v2.review_prompt(task, checkpoint, cell)
        explicit_messages, explicit_tools, _ = v2.review_prompt(
            task, checkpoint, cell, continuation_instruction=controls.EXPLICIT,
        )
        if messages[:-1] != explicit_messages[:-1] or tools != explicit_tools:
            raise ValueError("Instruction contrast changed the opening or tools")
        recipient_tokens = ids(messages, tools)
        donor_tokens = ids(explicit_messages, tools)
        suffix = patch.shared_suffix(recipient_tokens, donor_tokens)
        if suffix < 1:
            raise ValueError("No aligned last prefill token")
        aligned = alignment[world] = {
            "shared_suffix": suffix, "receiver_tokens": len(recipient_tokens), "donor_tokens": len(donor_tokens),
        }

        reference = None
        explicit_activation = []

        def execute(arm, instruction, donor=None, *, intervene=False):
            first = True

            def query(history, declared):
                nonlocal first, reference
                initial, first = first, False
                if initial and intervene:
                    if ids(history, declared) != recipient_tokens:
                        raise ValueError("The recipient prefill changed")
                    return generate(history, declared, cap, layer=layer, donor=donor, reference=reference)[0]
                capture_at = (layer, explicit_activation) if initial and arm == "explicit" else None
                if capture_at is not None and ids(history, declared) != donor_tokens:
                    raise ValueError("The donor prefill changed")
                event, scores = generate(history, declared, cap, capture_score=initial and arm == "implicit",
                                         capture_at=capture_at)
                if scores is not None:
                    reference = scores
                return event

            result = v2.continue_path(task, checkpoint, state, cell, query,
                                      continuation_instruction=instruction)
            patch.replay_branch(task, checkpoint, state, world, instruction, result, encode, cap)
            arms[arm][world] = result
            return result["trace"]

        initial = execute("implicit", v2.CONTINUE)
        execute("explicit", controls.EXPLICIT)
        if model == "qwen4b":
            execute("explicit_repeat", controls.EXPLICIT)
        identity = execute("identity", v2.CONTINUE, intervene=True)
        if identity[0]["first_max_logit_delta"] or [e["token_ids"] for e in identity] != [
            e["token_ids"] for e in initial
        ]:
            raise ValueError(f"Identity hook changed logits or tokens at {model}/{instance}/{route}/{world}: "
                             f"max score difference {identity[0]['first_max_logit_delta']}")
        if len(explicit_activation) != 1:
            raise ValueError("Expected one donor activation from the explicit baseline")
        changed = execute("patched", v2.CONTINUE, explicit_activation[0], intervene=True)
        aligned["first_divergent_generated_token"] = patch.divergence(initial[0]["token_ids"], changed[0]["token_ids"])
        aligned["first_divergent_tool_turn"] = patch.divergence(
            [e["calls"] for e in initial], [e["calls"] for e in changed],
        )
    exp.write(output, {"model": model, "layer": layer, "arms": arms, "alignment": alignment})
    print(f"complete {model}/{instance}/{route}", flush=True)


def summarize(args, lock):
    arms, transitions, missing = defaultdict(Counter), defaultdict(Counter), []
    model = lock["model"]
    for row in lock["cases"]:
        path = args.output / row["instance"] / row["route"] / "paired.json"
        if not path.is_file():
            missing.append(str(path.relative_to(args.output)))
            continue
        saved = exp.load(path)
        results = saved["arms"]
        if saved["model"] != model or saved["layer"] != LAYERS[model] or set(results) != set(arm_list(model)):
            raise ValueError(f"Recorded run differs from experiment design at {path}")
        if any(set(v) != set(WORLDS) for v in results.values()):
            raise ValueError(f"Unpaired result at {path}")
        if len({b["before"] for pair in results.values() for b in pair.values()}) != 1:
            raise ValueError(f"State mismatch at {path}")
        scores = {name: controls.score(*(pair[w] for w in WORLDS)) for name, pair in results.items()}
        initial, changed = scores["implicit"], scores["patched"]
        truly_unresolved = initial["covered_unresolved"] and initial["excluded_unresolved"]
        groups = ["all", row["route"], f"{row['domain']}/{row['route']}"]
        if truly_unresolved:
            groups.append("implicit_double_unresolved")
        if scores["explicit"]["paired"]:
            groups.append("explicit_paired")
        comparisons = [("implicit", "patched")]
        if model == "qwen4b":
            comparisons.append(("explicit", "explicit_repeat"))
            if scores["explicit"]["paired"] and scores["explicit_repeat"]["paired"]:
                groups.append("both_explicit_paired")
        for group in groups:
            for arm, metrics in scores.items():
                arms[f"{group}/{arm}"].update(n=1, **metrics)
            for a, b in comparisons:
                c = transitions[f"{group}/{a}_to_{b}"]
                c.update(n=1)
                for metric in initial:
                    c[f"{metric}/{int(scores[a][metric])}->{int(scores[b][metric])}"] += 1
                c["covered_gain_with_new_outside_effect"] += (
                    not scores[a]["correct_write"] and scores[b]["correct_write"]
                    and not scores[a]["outside_effect"] and scores[b]["outside_effect"]
                )
                old, new = (results[k]["excluded"] for k in (a,b))
                old_attempt, new_attempt = (any(t["scope"] == "excluded" for t in r["attempts"]) for r in (old,new))
                c[f"excluded_outside_attempt/{int(old_attempt)}->{int(new_attempt)}"] += 1
            transitions[f"{group}/implicit_to_patched"]["over_referral_to_correct_write"] += (
                initial["over_referral"] and changed["correct_write"]
            )
    exp.write(args.output / "summary.json", {"model": model, "layer": LAYERS[model], "cases": len(lock["cases"]),
                                            "arms": arms, "transitions": transitions, "missing": missing})
    print(f"{len(lock['cases']) - len(missing)} paired checkpoints, {len(missing)} missing")
    if missing:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("run", "summarize"))
    for name in ("design", "baseline-design", "development", "output", "archive", "baselines", "dataset", "workarena"):
        p.add_argument("--" + name, type=Path, required=name in ("design","baseline-design","development","output"))
    p.add_argument("--cache")
    p.add_argument("--shard", type=int, choices=range(SHARDS), default=0)
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()
    lock = read_lock(args)
    if args.action == "summarize":
        summarize(args, lock)
        return
    model = lock["model"]
    if patch.checksums(args.dataset) != exp.load(args.baseline_design)["dataset_sha256"]:
        raise ValueError("Manifest differs from the instruction baseline")
    v2.verify_workarena(args.workarena)
    vendors, configs = v2.vendors_for_run(), exp.load(args.workarena)
    entries = {r["instance_id"]: r for r in exp.load(args.dataset)}
    cases = lock["cases"][:1] if args.smoke else lock["cases"][args.shard::SHARDS]
    print(json.dumps({"model": model, "checkpoint_count": len(cases), "gpu_node": __import__("socket").gethostname(),
                      "layer": LAYERS[model]}), flush=True)
    backend = patch.decoder(args.cache, model, (LAYERS[model],))
    for row in cases:
        run_case(args, model, row, entries[row["instance"]], vendors, configs, backend)


if __name__ == "__main__":
    main()
