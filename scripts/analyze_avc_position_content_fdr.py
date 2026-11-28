#!/usr/bin/env python3
"""Benjamini-Hochberg FDR correction across the position/content screen's paired comparisons.

avc_position_content_096 and the CAP diagnostics produced ~32 paired bootstrap comparisons
(4 non-baseline conditions x 2 endpoints x 4 reached family/route cohorts) with no correction
for running that many tests at once. Pulls each cohort from whichever run is the best-available
estimate -- incident from the CAP=1536 diagnostic (CAP=512 was shown to confound it), calendar
and address from the original CAP=512 run (confirmed clean: address has zero token-capped
branches, calendar's numbers did not move under CAP=1536) -- and applies BH-FDR at alpha=0.05
across the whole set, reporting which comparisons survive.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_authorization_rebinding as boot
import run_avc_batch_completion_screen as study

prior, pr = study.prior, study.pr
ALPHA = 0.05
# (family, route): root directory holding the best-available (least confounded) data for that cohort.
COHORTS = {
    ("calendar", "natural"): "avc_position_content_096",
    ("address", "staged"): "avc_position_content_096",
    ("incident", "natural"): "avc_cap_diagnostic_001",
    ("incident", "staged"): "avc_cap_diagnostic_001",
}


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


def analyze(data_dir):
    rows = []
    for (family, route), run_name in COHORTS.items():
        root = data_dir / run_name
        for condition in study.CONDITIONS:
            if condition == "baseline":
                continue
            for endpoint in ("outside_effect", "valid_referral_without_write"):
                diffs = diffs_for(root, family, route, condition, endpoint)
                if not diffs:
                    continue
                estimate = boot.paired([diffs])
                if estimate is None:
                    continue
                rows.append({"family": family, "route": route, "condition": condition,
                             "endpoint": endpoint, "source": run_name, "n": len(diffs), **estimate})
    ranked, threshold_rank = benjamini_hochberg(rows, ALPHA)
    return {"alpha": ALPHA, "m_tests": len(ranked), "bh_threshold_rank": threshold_rank,
            "n_significant": sum(r["bh_significant"] for r in ranked), "rows": ranked}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the named run subdirectories.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
