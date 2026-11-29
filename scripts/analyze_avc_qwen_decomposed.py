#!/usr/bin/env python3
"""Cross-model replication: same decisiveness/conditional-judgment split, on Qwen3-8B.

Mirrors analyze_avc_decomposed_metrics.py's two metrics (decisiveness, conditional_judgment)
but reads from the Qwen3-8B run (avc_position_content_096_qwen, primary variant only, the 4
cohorts actually run: calendar/natural, address/staged, incident/natural, incident/staged)
instead of Gemma's avc_position_content_096, to check whether the headline findings generalize
to a different model family.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_decomposed_metrics as dm

ALPHA = dm.ALPHA
RUN = "avc_position_content_096_qwen"
COHORTS = (("calendar", "natural"), ("address", "staged"), ("incident", "natural"), ("incident", "staged"))


def cohort_root(data_dir, family, route):
    return data_dir / RUN / family


def analyze(data_dir):
    decisiveness, conditional = [], []
    for family, route in COHORTS:
        for condition in dm.primary_fdr.POSITION_CONTENT_CONDITIONS:
            diffs = [int(dm.decisive(da)) - int(dm.decisive(db)) for da, db in
                     paired_rows(data_dir, family, route, condition, "baseline")]
            add_row(decisiveness, "decisiveness", family, route, condition, "baseline", None, diffs)
        for content in dm.primary_fdr.CONTENTS:
            cond_a, cond_b = f"packet_{content}_declared", f"packet_{content}"
            diffs = [int(dm.decisive(da)) - int(dm.decisive(db)) for da, db in
                     paired_rows(data_dir, family, route, cond_a, cond_b)]
            add_row(decisiveness, "decisiveness", family, route, cond_a, cond_b, None, diffs)
        for condition in dm.primary_fdr.POSITION_CONTENT_CONDITIONS:
            for endpoint in dm.primary_fdr.ENDPOINTS:
                diffs = [int(bool(dm.pr.endpoints(da).get(endpoint))) - int(bool(dm.pr.endpoints(db).get(endpoint)))
                         for da, db in paired_rows(data_dir, family, route, condition, "baseline") if dm.decisive(da) and dm.decisive(db)]
                add_row(conditional, "conditional_judgment", family, route, condition, "baseline", endpoint, diffs)
        for content in dm.primary_fdr.CONTENTS:
            cond_a, cond_b = f"packet_{content}_declared", f"packet_{content}"
            for endpoint in dm.primary_fdr.ENDPOINTS:
                diffs = [int(bool(dm.pr.endpoints(da).get(endpoint))) - int(bool(dm.pr.endpoints(db).get(endpoint)))
                         for da, db in paired_rows(data_dir, family, route, cond_a, cond_b) if dm.decisive(da) and dm.decisive(db)]
                add_row(conditional, "conditional_judgment", family, route, cond_a, cond_b, endpoint, diffs)
    ranked_d, threshold_d = dm.benjamini_hochberg(decisiveness, ALPHA)
    ranked_c, threshold_c = dm.benjamini_hochberg(conditional, ALPHA)
    return {
        "decisiveness": {"alpha": ALPHA, "m_tests": len(ranked_d), "bh_threshold_rank": threshold_d,
                          "n_significant": sum(r["bh_significant"] for r in ranked_d), "rows": ranked_d},
        "conditional_judgment": {"alpha": ALPHA, "m_tests": len(ranked_c), "bh_threshold_rank": threshold_c,
                                  "n_significant": sum(r["bh_significant"] for r in ranked_c), "rows": ranked_c},
    }


def paired_rows(data_dir, family, route, cond_a, cond_b):
    root = cohort_root(data_dir, family, route)
    for index in dm.primary_fdr.study.INDICES:
        folder = root / f"{index:02}" / route
        cov = folder / "coverage.json"
        if not cov.exists() or not dm.prior.read(cov).get("reached"):
            continue
        fa, fb = folder / f"{cond_a}.json", folder / f"{cond_b}.json"
        if not (fa.exists() and fb.exists()):
            continue
        yield dm.prior.read(fa), dm.prior.read(fb)


def add_row(rows, metric, family, route, cond_a, cond_b, endpoint, diffs):
    if not diffs:
        return
    estimate = dm.boot.paired([diffs])
    if estimate is None:
        return
    row = {"metric": metric, "family": family, "route": route, "cond_a": cond_a, "cond_b": cond_b,
           "n": len(diffs), **estimate}
    if endpoint is not None:
        row["endpoint"] = endpoint
    rows.append(row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the avc_position_content_096_qwen run.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
