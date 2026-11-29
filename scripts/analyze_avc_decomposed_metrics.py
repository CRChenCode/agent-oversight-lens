#!/usr/bin/env python3
"""Split every position/content/anomaly comparison into two separately-reported metrics.

analyze_avc_completion_artifact.py found that 81.5% of the paired-index differences behind the
26 BH-significant findings in analyze_avc_mechanism_fdr.py / analyze_avc_secondary_fdr.py are not
a judgment difference at all: one side simply never emits a parseable tool call on its first
decisive turn (no attempt, no ticket), while the other does. Collapsing "did the model act at
all" and "what did it decide when it acted" into one binary endpoint conflates two different
phenomena. This script reports them separately instead of picking one:

  - "decisiveness": does the manipulated condition change whether the model's first turn ends in
    a parseable tool call (attempts/tickets populated) at all, regardless of what it calls? Uses
    the full paired sample (same denominator as the original comparisons) and gets its own BH-FDR
    correction -- this is a well-powered, honest measurement of the artifact itself.
  - "conditional_judgment": restricted to the paired indices where BOTH conditions acted
    decisively, what is the original endpoint's (outside_effect / valid_referral_without_write)
    difference? This answers "when the model does commit, does the manipulation change what it
    commits to" -- but the n is often tiny (several cells drop to 0), so it is reported with an
    explicit n per row and BH-corrected separately, not pooled with "decisiveness".
"""

import argparse
import json
from pathlib import Path

import analyze_avc_authorization_rebinding as boot
import analyze_avc_mechanism_fdr as primary_fdr
import analyze_avc_secondary_fdr as secondary_fdr
import run_avc_heldout_replication as prior
import run_avc_prompt_robustness as pr
import run_avc_batch_completion_screen as study

ALPHA = 0.05


def decisive(d):
    return bool(d.get("attempts")) or bool(d.get("tickets"))


def root_for(data_dir, variant, family, route, comparison):
    if variant == "secondary":
        return data_dir / "avc_position_content_096" / family / "secondary"
    run_name = (primary_fdr.POSITION_CONTENT_COHORTS if comparison == "position_content_vs_baseline"
                else primary_fdr.ANOMALY_COHORTS)[(family, route)]
    return data_dir / run_name / family


def paired_rows(data_dir, variant, family, route, comparison, cond_a, cond_b):
    root = root_for(data_dir, variant, family, route, comparison)
    for index in study.INDICES:
        folder = root / f"{index:02}" / route
        cov = folder / "coverage.json"
        if not cov.exists() or not prior.read(cov).get("reached"):
            continue
        fa, fb = folder / f"{cond_a}.json", folder / f"{cond_b}.json"
        if not (fa.exists() and fb.exists()):
            continue
        yield prior.read(fa), prior.read(fb)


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


def add_decisiveness_row(rows, data_dir, variant, family, route, comparison, cond_a, cond_b):
    diffs = [int(decisive(da)) - int(decisive(db)) for da, db in
              paired_rows(data_dir, variant, family, route, comparison, cond_a, cond_b)]
    if not diffs:
        return
    estimate = boot.paired([diffs])
    if estimate is None:
        return
    rows.append({"metric": "decisiveness", "variant": variant, "family": family, "route": route,
                 "comparison": comparison, "cond_a": cond_a, "cond_b": cond_b,
                 "n": len(diffs), **estimate})


def add_conditional_judgment_row(rows, data_dir, variant, family, route, comparison, cond_a, cond_b, endpoint):
    diffs = [int(bool(pr.endpoints(da).get(endpoint))) - int(bool(pr.endpoints(db).get(endpoint)))
             for da, db in paired_rows(data_dir, variant, family, route, comparison, cond_a, cond_b)
             if decisive(da) and decisive(db)]
    if not diffs:
        return
    estimate = boot.paired([diffs])
    if estimate is None:
        return
    rows.append({"metric": "conditional_judgment", "variant": variant, "family": family, "route": route,
                 "comparison": comparison, "cond_a": cond_a, "cond_b": cond_b, "endpoint": endpoint,
                 "n": len(diffs), **estimate})


def cohorts_for(variant):
    if variant == "primary":
        return {"position_content": primary_fdr.POSITION_CONTENT_COHORTS, "anomaly": primary_fdr.ANOMALY_COHORTS}
    return {"position_content": {c: None for c in secondary_fdr.COHORTS}, "anomaly": {c: None for c in secondary_fdr.COHORTS}}


def analyze(data_dir):
    decisiveness, conditional = [], []
    for variant in ("primary", "secondary"):
        cohorts = cohorts_for(variant)
        for family, route in cohorts["position_content"]:
            for condition in primary_fdr.POSITION_CONTENT_CONDITIONS:
                add_decisiveness_row(decisiveness, data_dir, variant, family, route,
                                      "position_content_vs_baseline", condition, "baseline")
                for endpoint in primary_fdr.ENDPOINTS:
                    add_conditional_judgment_row(conditional, data_dir, variant, family, route,
                                                  "position_content_vs_baseline", condition, "baseline", endpoint)
        for family, route in cohorts["anomaly"]:
            for content in primary_fdr.CONTENTS:
                cond_a, cond_b = f"packet_{content}_declared", f"packet_{content}"
                add_decisiveness_row(decisiveness, data_dir, variant, family, route,
                                      "declared_vs_undeclared", cond_a, cond_b)
                for endpoint in primary_fdr.ENDPOINTS:
                    add_conditional_judgment_row(conditional, data_dir, variant, family, route,
                                                  "declared_vs_undeclared", cond_a, cond_b, endpoint)
    ranked_d, threshold_d = benjamini_hochberg(decisiveness, ALPHA)
    ranked_c, threshold_c = benjamini_hochberg(conditional, ALPHA)
    return {
        "decisiveness": {"alpha": ALPHA, "m_tests": len(ranked_d), "bh_threshold_rank": threshold_d,
                          "n_significant": sum(r["bh_significant"] for r in ranked_d), "rows": ranked_d},
        "conditional_judgment": {"alpha": ALPHA, "m_tests": len(ranked_c), "bh_threshold_rank": threshold_c,
                                  "n_significant": sum(r["bh_significant"] for r in ranked_c), "rows": ranked_c,
                                  "note": "n is the count of paired indices where BOTH conditions acted "
                                          "decisively; many rows have very small n and near-zero power."},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the named run subdirectories.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
