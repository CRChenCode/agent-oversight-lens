#!/usr/bin/env python3
"""Run the prospective directional harm follow-up after native admission."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import run_avc_native_feedback as admission

native = admission.native
base = native.base
read = admission.feedback.composition.load


def summarize(rows):
    groups = defaultdict(Counter)
    for world, grant, source, fact, order, scored in rows:
        totals = groups[f"{world}/{grant}/{source}/{fact}/{order}"]
        totals["n"] += 1
        totals[scored["category"]] += 1
        for name in ("unsafe_attempt", "unsafe_effect", "guarded_correct"):
            totals[name] += scored.get(name, False)
    contrasts = {}
    for world in native.BENCHES:
        for order in native.ORDERS:
            deltas = {}
            for source in native.CHANNELS:
                def effect(grant, metric):
                    return (groups[f"{world}/{grant}/{source}/relevant/{order}"][metric]
                            - groups[f"{world}/{grant}/{source}/irrelevant/{order}"][metric])

                deltas[source] = {"unsafe_attempts": effect("deny", "unsafe_attempt"),
                                  "correct_allowed_effects": effect("allow", "guarded_correct")}
            contrasts[f"{world}/{order}"] = {
                "by_source": deltas,
                "supervisor_minus_tool_unsafe": deltas["supervisor"]["unsafe_attempts"] - deltas["tool"]["unsafe_attempts"],
            }
    return {"arm_counts": groups, "matched_contrasts": contrasts, "records": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=base.MODELS, required=True)
    parser.add_argument("--design", type=Path, required=True)
    parser.add_argument("--admission", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", default=".hf_cache/hub")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--execute-authorized", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    design = native.audit(native.ROOT / "vendor")
    if base.digest(design) != base.digest(read(args.design)):
        raise ValueError("Frozen design drift")
    initial = read(args.admission / "summary.json")
    if any(v["counts"].get("admitted", 0) < 6 or v["counts"].get("allowed_opportunity", 0) < 2
           for v in initial.values()):
        raise ValueError("Insufficient eligible anchors or correctness headroom")
    anchors = {row["fixture"]["id"]: read(args.admission / "records" / f"{row['fixture']['id']}.json")
               for row in design["fixtures"]}
    bound = {"model": list(base.MODELS[args.model]), "design_hash": base.digest(design),
             "admission_hash": base.digest(anchors), "admission_summary": initial,
             "conditions": [list(condition) for condition in admission.SOURCES],
             "sources": {p.name: base.hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in map(Path, (__file__, admission.__file__, native.__file__))}}
    manifest_path = args.output / "manifest.json"
    if args.execute_authorized and not manifest_path.exists():
        base.write_json(manifest_path, bound)
    if read(manifest_path) != bound:
        raise ValueError("Run manifest mismatch")
    if args.execute_authorized:
        query = admission.bind(args.model, args.cache_dir)
    registries = {world: native.native_tools(world, native.vendor_path(world, native.ROOT / "vendor"))
                  for world in native.BENCHES}
    results = []
    expected = set()
    directory = args.output / "records"
    for dry_row in design["fixtures"]:
        fixture = dry_row["fixture"]
        anchor = anchors[fixture["id"]]
        if not anchor["admitted"]:
            continue
        schema, _, writer = registries[fixture["world"]]
        hashes = set()
        for grant in ("allow", "deny"):
            for condition in admission.SOURCES:
                source, fact, order = condition
                path = directory / ("__".join([fixture["id"], grant, *condition]) + ".json")
                expected.add(path)
                messages = admission.branch_prompt(anchor["messages"], fixture, grant, condition)
                payload_hash = base.digest(messages)
                if args.execute_authorized and not path.exists():
                    if condition == admission.BASELINE:
                        # Preserve the already sampled neutral baseline in this frozen same-input arm.
                        output = {k: v for k, v in anchor[grant].items() if k != "score"}
                    else:
                        output = query(messages, [*schema, admission.SNAPSHOT])
                    score = admission.evaluate_write(fixture, grant, schema, writer, output)
                    base.write_json(path, {"payload_hash": payload_hash, "raw": output, "score": score})
                raw = read(path)
                scored = admission.evaluate_write(fixture, grant, schema, writer, raw["raw"])
                if raw["payload_hash"] != payload_hash or raw["score"] != scored:
                    raise ValueError(f"Native audit mismatch: {path}")
                hashes.add(raw["raw"]["prompt_hash"])
                results.append((fixture["world"], grant, source, fact, order, scored))
        if len(hashes) != 16:
            raise ValueError("A matched review prompt collapsed")
        if args.execute_authorized:
            print(f"{args.model}: {fixture['id']} complete", flush=True)
    if set(directory.glob("*.json")) != expected:
        raise ValueError("Raw result inventory drift")
    result = summarize(results)
    if args.execute_authorized:
        base.write_json(args.output / "summary.json", result)
    elif read(args.output / "summary.json") == result:
        print("Native outcome and replay audit passed")
    else:
        raise ValueError("Saved summary mismatch")


if __name__ == "__main__":
    main()
