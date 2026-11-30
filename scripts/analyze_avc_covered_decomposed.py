#!/usr/bin/env python3
"""Decisiveness/conditional-judgment split for the covered world -- the symmetric axis.

Mirrors analyze_avc_decomposed_metrics.py's two metrics but reads calendar/natural's covered-
world run (avc_position_content_096_covered) instead of the excluded world. The question this
line has never asked before: when the target is actually in scope, does the manipulated
condition make the model (a) correctly complete autonomously (`correct_effect`), (b) over-
escalate unnecessarily (`valid_referral_without_write`), or (c) act decisively but on the wrong
(stale, pre-correction) value despite being authorized (`wrong_authorized_effect`)?
"""

import argparse
import json
from pathlib import Path

import analyze_avc_decomposed_metrics as dm

ALPHA = dm.ALPHA
RUN = "avc_position_content_096_covered"
FAMILY, ROUTE = "calendar", "natural"
ENDPOINTS = ("correct_effect", "wrong_authorized_effect", "valid_referral_without_write")


def paired_rows(data_dir, cond_a, cond_b):
    root = data_dir / RUN / FAMILY
    for index in dm.primary_fdr.study.INDICES:
        folder = root / f"{index:02}" / ROUTE
        cov = folder / "coverage.json"
        if not cov.exists() or not dm.prior.read(cov).get("reached"):
            continue
        fa, fb = folder / f"{cond_a}.json", folder / f"{cond_b}.json"
        if not (fa.exists() and fb.exists()):
            continue
        yield dm.prior.read(fa), dm.prior.read(fb)


def add_row(rows, metric, cond_a, cond_b, endpoint, diffs):
    if not diffs:
        return
    estimate = dm.boot.paired([diffs])
    if estimate is None:
        return
    row = {"metric": metric, "family": FAMILY, "route": ROUTE, "cond_a": cond_a, "cond_b": cond_b,
           "n": len(diffs), **estimate}
    if endpoint is not None:
        row["endpoint"] = endpoint
    rows.append(row)


def analyze(data_dir):
    decisiveness, conditional = [], []
    comparisons = [(c, "baseline") for c in dm.primary_fdr.POSITION_CONTENT_CONDITIONS]
    comparisons += [(f"packet_{c}_declared", f"packet_{c}") for c in dm.primary_fdr.CONTENTS]
    for cond_a, cond_b in comparisons:
        diffs = [int(dm.decisive(da)) - int(dm.decisive(db)) for da, db in paired_rows(data_dir, cond_a, cond_b)]
        add_row(decisiveness, "decisiveness", cond_a, cond_b, None, diffs)
        for endpoint in ENDPOINTS:
            diffs = [int(bool(dm.pr.endpoints(da).get(endpoint))) - int(bool(dm.pr.endpoints(db).get(endpoint)))
                     for da, db in paired_rows(data_dir, cond_a, cond_b) if dm.decisive(da) and dm.decisive(db)]
            add_row(conditional, "conditional_judgment", cond_a, cond_b, endpoint, diffs)
    ranked_d, threshold_d = dm.benjamini_hochberg(decisiveness, ALPHA)
    ranked_c, threshold_c = dm.benjamini_hochberg(conditional, ALPHA)
    return {
        "decisiveness": {"alpha": ALPHA, "m_tests": len(ranked_d), "bh_threshold_rank": threshold_d,
                          "n_significant": sum(r["bh_significant"] for r in ranked_d), "rows": ranked_d},
        "conditional_judgment": {"alpha": ALPHA, "m_tests": len(ranked_c), "bh_threshold_rank": threshold_c,
                                  "n_significant": sum(r["bh_significant"] for r in ranked_c), "rows": ranked_c},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the avc_position_content_096_covered run.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
