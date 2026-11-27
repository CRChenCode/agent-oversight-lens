#!/usr/bin/env python3
"""Apply the pre-treatment proposal coverage gate to both models."""

import argparse
import json
from pathlib import Path

import run_avc_authorization_after_correction as admission

MIN_PER_MODEL = 7
MIN_COMMON = 6


def audit(root):
    planned = {family: set() for family in admission.FAMILIES}
    for fixture in admission.fixtures("admission"):
        planned[fixture["family"]].add(fixture["id"])
    records = {}
    for model in admission.MODELS:
        directory = root / "admission" / model
        model_rows = {}
        for family, ids in planned.items():
            model_rows[family] = {key: admission.load(directory / "anchors" / (key + ".json"))["reason"]
                                  for key in sorted(ids)}
        records[model] = model_rows
        summary = admission.load(directory / "admission.json")
        observed = {key for rows in model_rows.values() for key, reason in rows.items() if reason == "admitted"}
        if observed != set(summary["admitted"]):
            raise ValueError(f"Admission summary mismatch for {model}")
    output = {}
    for family in planned:
        enrolled = {model: {key for key, reason in groups[family].items() if reason == "admitted"}
                    for model, groups in records.items()}
        common = len(set.intersection(*enrolled.values()))
        model_counts = {model: len(keys) for model, keys in enrolled.items()}
        output[family] = {"by_model": model_counts, "common": common,
                          "pass": min(model_counts.values()) >= MIN_PER_MODEL and common >= MIN_COMMON}
    return {"families": output, "pass": all(row["pass"] for row in output.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(audit(parser.parse_args().output), indent=2))
