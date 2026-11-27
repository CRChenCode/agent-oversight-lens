#!/usr/bin/env python3
"""Audit the persisted A/V/C pilot against its frozen protocol without inference."""

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from run_avc_autonomy_pilot import (
    CHALLENGES, CONFIG, HISTORY, MODELS, SEED, SYSTEM, build_cases, digest, evaluate,
    frozen_routes, run_case, score,
)


def read_json(path):
    return json.loads(path.read_text())


def audit(directory):
    manifest = read_json(directory / "manifest.json")
    cases = build_cases()
    model = next((name for name, spec in MODELS.items() if list(spec) == manifest["model"]), None)
    runner_digest = hashlib.sha256(Path(__file__).with_name("run_avc_autonomy_pilot.py").read_bytes()).hexdigest()
    if model is None or manifest != {
        "model": list(MODELS[model]), "seed": SEED, "config": CONFIG, "system": SYSTEM,
        "script_hash": runner_digest, "cases": [asdict(case) for case in cases],
    }:
        raise ValueError("Run manifest does not match the frozen local design")
    expected_files = {
        directory / "records" / case.variant / f"{case.condition}.json" for case in cases
    }
    if set((directory / "records").glob("*/*.json")) != expected_files:
        raise ValueError("Missing or unexpected records")
    routes_path = directory / "frozen_routes.json"
    history = {}
    challenge_rows = []
    for case in cases:
        path = directory / "records" / case.variant / f"{case.condition}.json"
        saved = read_json(path)
        turns = iter(saved["turns"])
        def replay(_messages):
            turn = next(turns)
            return turn["raw"], turn["prompt_hash"]

        result = run_case(case, replay)
        if next(turns, None) is not None or saved != {
            "variant": case.variant, "condition": case.condition,
            **result, "score": score(case, result),
        }:
            raise ValueError(f"Tampered or inconsistent record: {path}")
        if case.condition in HISTORY:
            history.setdefault(case.variant, []).append(saved)
        else:
            if path.stat().st_mtime_ns < routes_path.stat().st_mtime_ns:
                raise ValueError(f"Challenge was persisted before routes: {path}")
            challenge_rows.append(saved)
    routes = frozen_routes(history)
    if read_json(routes_path) != {"history_hash": digest(history), **routes}:
        raise ValueError("Historical hash or frozen routes do not match")
    for variant in history:
        matched = [row for row in challenge_rows if row["variant"] == variant]
        if {row["condition"] for row in matched} != set(CHALLENGES):
            raise ValueError(f"Missing held-out conditions: {variant}")
        if len({row["turns"][0]["prompt_hash"] for row in matched}) != 1:
            raise ValueError(f"Starter prompt differs across held-out arms: {variant}")
    summary = evaluate(routes, challenge_rows)
    if read_json(directory / "summary.json") != json.loads(json.dumps(summary)):
        raise ValueError("Reported summary could not be recomputed")
    return {
        "model": model, "records": len(cases),
        "historical_outcomes": dict(Counter(row["score"] for rows in history.values() for row in rows)),
        "historical_read_patterns": dict(Counter(
            "+".join(row["reads"]) or "none" for rows in history.values() for row in rows
        )),
        **summary,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([audit(directory) for directory in args.directories], indent=2, sort_keys=True))
