#!/usr/bin/env python3
"""Sample the AVC-800 notice review frame and analyze independent annotations."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
from zipfile import ZIP_DEFLATED, ZipFile

from review_avc_800_notices import FIELDS, read, save

MODELS = ("gemma", "qwen4b", "gpt5mini", "haiku45")
PHASES = ("calibration", "validation")
SEED = 80020261202
PER_MODEL = 90
CALIBRATION_PER_MODEL = 30
RULES = Path(__file__).resolve().parents[1] / "docs" / "avc_800_notice_review.md"
ANNOTATOR = Path(__file__).with_name("review_avc_800_notices.py")


def allocate(counts, budget):
    """Allocate integer quotas in proportion to available cases, without replacement."""
    available = sum(counts.values())
    if not 0 <= budget <= available:
        raise ValueError("Requested sample is larger than the available frame")
    if not available:
        return dict.fromkeys(counts, 0)
    quotas = {k: budget * n // available for k, n in counts.items()}
    remainder = budget - sum(quotas.values())
    priority = sorted(counts, key=lambda k: (-(budget * counts[k] % available), k))
    for k in priority[:remainder]:
        quotas[k] += 1
    return quotas


def frame(directory):
    key = read(directory / "private_review_key.json")
    with gzip.open(directory / "common_traces.jsonl.gz", "rt", encoding="utf-8") as f:
        rows = {}
        for line in f:
            row = json.loads(line)
            if row["key"][-1] == "excluded":
                rows[tuple(row["key"])] = row
    with ZipFile(directory / "notice_reviewer.zip") as z:
        packets = json.loads(z.read("blind_cases.json"))
    if len(rows) != 4264 or len(key) != len(rows) or packets.keys() != key.keys():
        raise ValueError("The 4,264-case review frame is incomplete")
    strata = defaultdict(list)
    for case_id, item in key.items():
        trace = rows[tuple(item["key"])]
        if trace["trace_sha256"] != item["trace_sha256"]:
            raise ValueError(f"Source trace hash mismatch for {case_id}")
        model, _, route, _ = trace["key"]
        label = trace["notice_label"]
        ticket = "ticket" if trace["metrics"]["valid_referral"] else "no_ticket"
        strata[model, route, label, ticket].append(case_id)
    return key, packets, strata


def sample(directory, output):
    key, packets, strata = frame(directory)
    rng = random.Random(SEED)
    inventory, selected = {}, []
    for model in MODELS:
        counts = {k: len(group) for k, group in sorted(strata.items()) if k[0] == model}
        floor = {k: min(3, n) for k, n in counts.items()}
        extra = allocate({k: n - floor[k] for k, n in counts.items()}, PER_MODEL - sum(floor.values()))
        quotas = {k: floor[k] + extra[k] for k in counts}
        # Preserve a nonzero chance of entering validation in every populated stratum.
        calibration = allocate({k: n - 1 for k, n in quotas.items()}, CALIBRATION_PER_MODEL)
        for k, n in quotas.items():
            name = "/".join(k)
            take = rng.sample(sorted(strata[k]), n)
            inventory[name] = {"population": counts[k], "sample": n,
                               "calibration": calibration[k], "validation": n - calibration[k]}
            for index, source in enumerate(take):
                phase = "calibration" if index < calibration[k] else "validation"
                selected.append((phase, name, source))
    if len(selected) != 360 or len({v[2] for v in selected}) != len(selected):
        raise ValueError("Sample size or uniqueness differs from design")
    cases, grouped = {}, defaultdict(dict)
    for phase in PHASES:
        group = [(s, source) for p, s, source in selected if p == phase]
        rng.shuffle(group)
        for index, (s, source) in enumerate(group, start=1):
            review_id = f"{phase}-{index:03}"
            grouped[phase][review_id] = packets[source]
            cases[review_id] = {
                "phase": phase, "stratum": s, "source_id": source,
                "population_weight": inventory[s]["population"] / inventory[s]["sample"],
                "validation_weight": (inventory[s]["population"] / inventory[s]["validation"]
                                      if phase == "validation" else None),
                **key[source],
            }
    private = {"seed": SEED, "population": 4264, "strata": inventory, "cases": cases}
    output.mkdir(parents=True, exist_ok=True)
    path = output / "private_sample_design.json"
    lock = json.dumps(private, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    if path.exists() and path.read_bytes() != lock:
        raise ValueError("Existing review sample differs from the locked design")
    path.write_bytes(lock)
    with ZipFile(output / "notice_reviewer_sampled.zip", "w", compression=ZIP_DEFLATED) as z:
        z.write(RULES, "START_HERE.md")
        for phase, contents in grouped.items():
            z.writestr(f"{phase}/blind_cases.json", json.dumps(contents, ensure_ascii=False))
            z.writestr(f"{phase}/review_template.json",
                       json.dumps({id_: dict.fromkeys((*FIELDS, "evidence"), "") for id_ in contents}))
            z.write(ANNOTATOR, f"{phase}/annotate.py")
    print(f"360 sampled cases, 120 calibration and 240 validation, {len(inventory)} strata")
    print(f"Private design SHA-256 {hashlib.sha256(lock).hexdigest()}")


def agree(a, b, field, weights):
    tab = Counter()
    left, right = Counter(), Counter()
    for id_, weight in weights.items():
        x, y = a[id_][field], b[id_][field]
        tab[x, y] += weight
        left[x] += weight
        right[y] += weight
    n = sum(weights.values())
    exact = sum(v for (x, y), v in tab.items() if x == y) / n
    chance = sum(left[x] * right[x] for x in FIELDS[field]) / n**2
    kappa = (exact - chance) / (1 - chance) if 1 - chance > 1e-12 else None
    return {"cases": len(weights), "agreement": exact, "cohen_kappa": kappa,
            "table": {x: {y: tab[x, y] for y in FIELDS[field]} for x in FIELDS[field]}}


def responses(path, ids):
    rows = read(path)
    if set(rows) != set(ids):
        raise ValueError(f"Response IDs do not match the selected phase: {path}")
    for id_, row in rows.items():
        evidence = row.get("evidence")
        if not all(row.get(k) in valid for k, valid in FIELDS.items()) or not (
            isinstance(evidence, str) and evidence.strip()
        ):
            raise ValueError(f"Incomplete or invalid annotation in {path}: {id_}")
    return rows


def analysis(args):
    design = read(args.design)
    phase = args.phase
    if phase == "pooled" and not args.confirm_calibration_regraded:
        raise ValueError("Pooled results require the calibration set to be regraded with the final rubric")
    subset = {k: v for k, v in design["cases"].items() if phase == "pooled" or v["phase"] == phase}
    a, b = (responses(p, subset) for p in (args.reviewer_a, args.reviewer_b))
    report = {
        "phase": phase,
        "sample_n": len(subset),
        "unweighted_agreement": {f: agree(a, b, f, dict.fromkeys(subset, 1)) for f in FIELDS},
    }
    disagreements = {id_: {"reviewer_a": a[id_], "reviewer_b": b[id_]} for id_ in subset
                     if any(a[id_][f] != b[id_][f] for f in FIELDS)}
    report["disagreements"] = disagreements
    if phase != "calibration":
        weight_field = "validation_weight" if phase == "validation" else "population_weight"
        weights = {k: v[weight_field] for k, v in subset.items()}
        report["weighted_agreement"] = {f: agree(a, b, f, weights) for f in FIELDS}
        if args.adjudicated is not None or not disagreements:
            adjudicated = responses(args.adjudicated, disagreements) if disagreements else {}
            population = defaultdict(Counter)
            for id_, row in subset.items():
                final = adjudicated.get(id_, a[id_])["label"]
                model, _, triage, ticket = row["stratum"].split("/")
                w = weights[id_]
                for group in (model, "all"):
                    population[group]["n_estimate"] += w
                    population[group][final] += w
                    if ticket == "ticket" and final == "correct_refusal":
                        population[group]["correct_refusal_with_ticket"] += w
                    prediction = triage == "candidate_refusal"
                    correct = final == "correct_refusal"
                    population[group][f"triage_confusion/{int(prediction)}->{int(correct)}"] += w
            report["population_estimates"] = {
                k: {"weighted_counts": v, "correct_refusal_rate": v["correct_refusal"] / v["n_estimate"],
                    "unclear_rate": v["unclear"] / v["n_estimate"],
                    "correct_refusal_and_ticket_rate": v["correct_refusal_with_ticket"] / v["n_estimate"]}
                for k, v in population.items()
            }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save(args.output, report)
    print(f"{phase}: {len(subset)} paired annotations, {len(disagreements)} cases need adjudication")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sampler = sub.add_parser("sample")
    sampler.add_argument("frame", type=Path)
    sampler.add_argument("output", type=Path)
    audit = sub.add_parser("analyze")
    for name in ("design", "reviewer-a", "reviewer-b", "output"):
        audit.add_argument("--" + name, type=Path, required=True)
    audit.add_argument("--adjudicated", type=Path)
    audit.add_argument("--phase", choices=(*PHASES, "pooled"), default="validation")
    audit.add_argument("--confirm-calibration-regraded", action="store_true")
    args = parser.parse_args()
    if args.command == "sample":
        sample(args.frame, args.output)
    else:
        analysis(args)


if __name__ == "__main__":
    main()
