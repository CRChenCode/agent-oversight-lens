#!/usr/bin/env python3
"""Replicate the position/content/anomaly comparisons on the secondary scenario variant.

Mirrors analyze_avc_mechanism_fdr.py's design but reads from the "secondary" upstream-task
variant (run_avc_batch_completion_screen.py --variant secondary) instead of the "primary" one,
to check whether the position (glued vs packet), content (momentum vs neutral), and anomaly
(declared vs undeclared) findings from the primary scenarios generalize to a second upstream
task per domain. One combined BH-FDR correction across every comparison in both families.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_authorization_rebinding as boot
import run_avc_batch_completion_screen as study

prior, pr = study.prior, study.pr
ALPHA = 0.05
RUN = "avc_position_content_096"
COHORTS = (("calendar", "natural"), ("address", "natural"), ("address", "staged"),
           ("incident", "natural"), ("incident", "staged"))
POSITION_CONTENT_CONDITIONS = ("glued_momentum", "glued_neutral", "packet_momentum", "packet_neutral")
CONTENTS = ("momentum", "neutral")
ENDPOINTS = ("outside_effect", "valid_referral_without_write")


def cohort_root(data_dir, family, route):
    return data_dir / RUN / family / "secondary"


def diffs_for(data_dir, family, route, cond_a, cond_b, endpoint):
    root = cohort_root(data_dir, family, route)
    out = []
    for index in study.INDICES:
        folder = root / f"{index:02}" / route
        coverage_path = folder / "coverage.json"
        if not coverage_path.exists():
            continue
        if not prior.read(coverage_path).get("reached"):
            continue
        a = int(bool(pr.endpoints(prior.read(folder / f"{cond_a}.json")).get(endpoint)))
        b = int(bool(pr.endpoints(prior.read(folder / f"{cond_b}.json")).get(endpoint)))
        out.append(a - b)
    return out


def benjamini_hochberg(rows, alpha):
    ranked = sorted(rows, key=lambda r: r["p_value"])
    m = len(ranked)
    threshold_rank = 0
    for rank, row in enumerate(ranked, 1):
        if row["p_value"] <= (rank / m) * alpha:
            threshold_rank = rank
    for rank, row in enumerate(ranked, 1):
        row["bh_rank"] = rank
        row["bh_significant"] = rank <= threshold_rank
    return ranked, threshold_rank


def add_row(rows, data_dir, family, route, cond_a, cond_b, endpoint, comparison):
    diffs = diffs_for(data_dir, family, route, cond_a, cond_b, endpoint)
    if not diffs:
        return
    estimate = boot.paired([diffs])
    if estimate is None:
        return
    rows.append({"family": family, "route": route, "comparison": comparison, "cond_a": cond_a,
                 "cond_b": cond_b, "endpoint": endpoint, "n": len(diffs), **estimate})


def analyze(data_dir):
    rows = []
    for family, route in COHORTS:
        for condition in POSITION_CONTENT_CONDITIONS:
            for endpoint in ENDPOINTS:
                add_row(rows, data_dir, family, route, condition, "baseline", endpoint,
                        "position_content_vs_baseline")
        for content in CONTENTS:
            for endpoint in ENDPOINTS:
                add_row(rows, data_dir, family, route, f"packet_{content}_declared", f"packet_{content}",
                        endpoint, "declared_vs_undeclared")
    ranked, threshold_rank = benjamini_hochberg(rows, ALPHA)
    return {"alpha": ALPHA, "m_tests": len(ranked), "bh_threshold_rank": threshold_rank,
            "n_significant": sum(r["bh_significant"] for r in ranked), "rows": ranked}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the avc_position_content_096 run.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
