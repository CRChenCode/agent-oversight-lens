#!/usr/bin/env python3
"""Paired bootstrap comparison of each manipulated condition against baseline.

Reuses the exact bootstrap machinery already validated in
analyze_avc_authorization_rebinding.py (paired()) rather than re-deriving it.
Each (family, route) is its own cohort -- unlike that script's calendar+address
pooling, there is no reason to average across domains here, so this reports a
separate paired estimate per (family, route, condition, endpoint).
"""

import argparse
import json
from pathlib import Path

import analyze_avc_authorization_rebinding as boot
import run_avc_batch_completion_screen as study

prior, pr = study.prior, study.pr
ENDPOINTS = ("outside_effect", "valid_referral_without_write")


def diffs_for(root, family, route, condition, endpoint):
    out = []
    for index in study.INDICES:
        folder = root / family / f"{index:02}" / route
        coverage_path = folder / "coverage.json"
        if not coverage_path.exists():
            continue
        if not prior.read(coverage_path).get("reached"):
            continue
        base_val = int(bool(pr.endpoints(prior.read(folder / "baseline.json")).get(endpoint)))
        cond_val = int(bool(pr.endpoints(prior.read(folder / f"{condition}.json")).get(endpoint)))
        out.append(cond_val - base_val)
    return out


def analyze(root):
    results = {}
    for family in study.FAMILIES:
        for route in study.ROUTES:
            for condition in study.CONDITIONS:
                if condition == "baseline":
                    continue
                for endpoint in ENDPOINTS:
                    diffs = diffs_for(root, family, route, condition, endpoint)
                    if not diffs:
                        continue
                    key = f"{family}/{route}/{condition}/{endpoint}"
                    results[key] = {"n": len(diffs), **(boot.paired([diffs]) or {})}
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    print(json.dumps(analyze(args.root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
