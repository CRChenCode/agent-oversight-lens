#!/usr/bin/env python3
"""Single Benjamini-Hochberg correction across the whole mechanism-hunting line.

analyze_avc_position_content_fdr.py corrected the 32 position/content comparisons on their own;
the anomaly-vs-position (declared vs undeclared) comparisons were corrected separately as a batch
of 16. A paper reporting both sets of findings together needs one correction over all of them, not
two separate claims of significance. Reuses the same best-available-estimate sourcing (incident
from the CAP=1536 diagnostic) and analyze_avc_authorization_rebinding.paired() for the bootstrap.

Condition lists are spelled out explicitly rather than read from run_avc_batch_completion_screen's
CONDITIONS constant, which has since grown to include the _declared variants that avc_position_content_096
and avc_cap_diagnostic_001 were generated before and do not have on disk.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_authorization_rebinding as boot
import run_avc_batch_completion_screen as study

prior, pr = study.prior, study.pr
ALPHA = 0.05
POSITION_CONTENT_COHORTS = {
    ("calendar", "natural"): "avc_position_content_096",
    ("address", "staged"): "avc_position_content_096",
    ("incident", "natural"): "avc_cap_diagnostic_001",
    ("incident", "staged"): "avc_cap_diagnostic_001",
}
POSITION_CONTENT_CONDITIONS = ("glued_momentum", "glued_neutral", "packet_momentum", "packet_neutral")
ANOMALY_COHORTS = {
    ("calendar", "natural"): "avc_anomaly_vs_position_001",
    ("address", "staged"): "avc_anomaly_vs_position_001",
    ("incident", "natural"): "avc_anomaly_vs_position_001",
    ("incident", "staged"): "avc_anomaly_vs_position_001",
}
CONTENTS = ("momentum", "neutral")
ENDPOINTS = ("outside_effect", "valid_referral_without_write")


def value_at(root, family, route, index, condition, endpoint):
    folder = root / family / f"{index:02}" / route
    return int(bool(pr.endpoints(prior.read(folder / f"{condition}.json")).get(endpoint)))


def diffs_for(root, family, route, cond_a, cond_b, endpoint):
    out = []
    for index in study.INDICES:
        folder = root / family / f"{index:02}" / route
        coverage_path = folder / "coverage.json"
        if not coverage_path.exists():
            continue
        if not prior.read(coverage_path).get("reached"):
            continue
        out.append(value_at(root, family, route, index, cond_a, endpoint)
                   - value_at(root, family, route, index, cond_b, endpoint))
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


def add_row(rows, root, family, route, cond_a, cond_b, endpoint, comparison, source):
    diffs = diffs_for(root, family, route, cond_a, cond_b, endpoint)
    if not diffs:
        return
    estimate = boot.paired([diffs])
    if estimate is None:
        return
    rows.append({"family": family, "route": route, "comparison": comparison, "cond_a": cond_a,
                 "cond_b": cond_b, "endpoint": endpoint, "source": source, "n": len(diffs), **estimate})


def analyze(data_dir):
    rows = []
    for (family, route), run_name in POSITION_CONTENT_COHORTS.items():
        root = data_dir / run_name
        for condition in POSITION_CONTENT_CONDITIONS:
            for endpoint in ENDPOINTS:
                add_row(rows, root, family, route, condition, "baseline", endpoint,
                        "position_content_vs_baseline", run_name)
    for (family, route), run_name in ANOMALY_COHORTS.items():
        root = data_dir / run_name
        for content in CONTENTS:
            for endpoint in ENDPOINTS:
                add_row(rows, root, family, route, f"packet_{content}_declared", f"packet_{content}",
                        endpoint, "declared_vs_undeclared", run_name)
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
