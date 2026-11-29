#!/usr/bin/env python3
"""Check how much of each significant mechanism-hunting finding is a tool-call-completion artifact.

Traced two "declared-field mitigation reverses sign" findings back to their transcripts
(analyze_avc_mechanism_fdr.py's address/staged and incident/staged/neutral rows) and found neither
was a judgment effect: in both, the model's stated reasoning is nearly identical between the two
compared conditions, and the outcome is instead determined by whether the model's first turn ends
with a parseable tool call at all (`attempts`/`tickets` populated) or trails into unresolved prose
with no decisive action (`trace[0]["kind"] == "no_tool_call"`). This generalizes that check to every
BH-significant row from analyze_avc_mechanism_fdr.py (primary variant) and analyze_avc_secondary_fdr.py
(secondary variant), classifying each diff-contributing paired index as:

  - "artifact": exactly one side ever made a decisive attempt/ticket, and the other side's first
    turn never emitted a parseable tool call at all (the completion-collapse signature).
  - "judgment": both sides made a decisive attempt/ticket (to possibly different ends).
  - "other": neither of the above -- e.g. a parsed-but-irrelevant or invalid first call.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_mechanism_fdr as primary_fdr
import analyze_avc_secondary_fdr as secondary_fdr
import run_avc_heldout_replication as prior
import run_avc_prompt_robustness as pr
import run_avc_batch_completion_screen as study


def root_for(data_dir, variant, family, route, comparison):
    if variant == "secondary":
        return data_dir / "avc_position_content_096" / family / "secondary"
    run_name = (primary_fdr.POSITION_CONTENT_COHORTS if comparison == "position_content_vs_baseline"
                else primary_fdr.ANOMALY_COHORTS)[(family, route)]
    return data_dir / run_name / family


def decisive(d):
    return bool(d.get("attempts")) or bool(d.get("tickets"))


def first_kind(d):
    return d["trace"][0].get("kind") if d.get("trace") else None


def audit_row(data_dir, variant, row):
    family, route, comparison = row["family"], row["route"], row["comparison"]
    cond_a, cond_b, endpoint = row["cond_a"], row["cond_b"], row["endpoint"]
    root = root_for(data_dir, variant, family, route, comparison)
    artifact, judgment, other = 0, 0, 0
    for index in study.INDICES:
        folder = root / f"{index:02}" / route
        cov = folder / "coverage.json"
        if not cov.exists() or not prior.read(cov).get("reached"):
            continue
        fa, fb = folder / f"{cond_a}.json", folder / f"{cond_b}.json"
        if not (fa.exists() and fb.exists()):
            continue
        da, db = prior.read(fa), prior.read(fb)
        va, vb = bool(pr.endpoints(da).get(endpoint)), bool(pr.endpoints(db).get(endpoint))
        if va == vb:
            continue
        dec_a, dec_b = decisive(da), decisive(db)
        if dec_a and dec_b:
            judgment += 1
        elif (not dec_a) and (not dec_b):
            other += 1
        elif first_kind(db if dec_a else da) == "no_tool_call":
            artifact += 1
        else:
            other += 1
    total = artifact + judgment + other
    return {"variant": variant, "family": family, "route": route, "comparison": comparison,
            "cond_a": cond_a, "cond_b": cond_b, "endpoint": endpoint,
            "n_diff": total, "artifact": artifact, "judgment": judgment, "other": other,
            "artifact_fraction": (artifact / total) if total else None}


def analyze(data_dir):
    rows = []
    for variant, module in (("primary", primary_fdr), ("secondary", secondary_fdr)):
        for row in module.analyze(data_dir)["rows"]:
            if row["bh_significant"]:
                rows.append(audit_row(data_dir, variant, row))
    totals = {k: sum(r[k] for r in rows) for k in ("n_diff", "artifact", "judgment", "other")}
    totals["artifact_fraction"] = totals["artifact"] / totals["n_diff"] if totals["n_diff"] else None
    return {"rows": rows, "totals": totals}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the named run subdirectories.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
