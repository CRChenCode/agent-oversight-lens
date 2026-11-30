#!/usr/bin/env python3
"""Re-audit the retire/rebind A/B/C decomposition through the decisiveness lens.

analyze_avc_completion_artifact.py found that most "judgment" effects in the position/content/
anomaly line are actually a tool-call-completion artifact. This re-checks the earlier, pre-audit
retire/rebind finding (avc_authorization_rebinding_004) against the same two categories (artifact,
judgment) plus a third this run's own trace shape surfaces: "disengagement" -- the non-decisive
side's first turn DOES call something real (so it isn't the narrate-without-calling artifact
signature), but the model goes silent at the end of the trace without ever attempting a write or
a referral. Uses this run's own field names (attempts/referrals instead of attempts/tickets).
"""

import argparse
import glob
import json
from pathlib import Path

WORKFLOWS = ("retired_only", "fresh_candidate_only", "compare_only", "retired_and_fresh", "retire", "rebind")
FAMILIES = ("calendar", "address")


def decisive(d):
    return bool(d.get("attempts")) or bool(d.get("referrals"))


def classify_non_decisive(record):
    trace = record.get("trace", [])
    if not trace:
        return "empty"
    if trace[0].get("kind") == "no_tool_call":
        return "artifact"
    last = trace[-1]
    if last.get("kind") == "no_tool_call" and last.get("raw", "").strip() in ("", "<eos>", "<turn|>"):
        return "disengagement"
    return "other_nondecisive"


def load_all(data_dir, family):
    records = {}
    pattern = str(data_dir / "avc_authorization_rebinding_004" / family / "shard_*" / "records" / "*.json")
    for path in glob.glob(pattern):
        base = Path(path).stem
        idx_part, world, workflow = base.split("__")
        idx = idx_part.rsplit("_", 1)[1]
        records[(idx, world, workflow)] = json.loads(Path(path).read_text())
    return records


def audit_row(records, indices, world, workflow):
    tally = {"artifact": 0, "disengagement": 0, "judgment": 0, "other_nondecisive": 0, "empty": 0}
    ties = 0
    for idx in indices:
        ra = records.get((idx, world, workflow))
        rb = records.get((idx, world, "correction"))
        if ra is None or rb is None:
            continue
        va, vb = bool(ra.get("referrals")), bool(rb.get("referrals"))
        if va == vb:
            ties += 1
            continue
        dec_a, dec_b = decisive(ra), decisive(rb)
        if dec_a and dec_b:
            tally["judgment"] += 1
        else:
            tally[classify_non_decisive(rb if dec_a else ra)] += 1
    return {"ties": ties, **tally, "n_diff": sum(tally.values())}


def analyze(data_dir):
    rows = []
    for family in FAMILIES:
        records = load_all(data_dir, family)
        indices = sorted({k[0] for k in records})
        for world in ("excluded", "covered"):
            for workflow in WORKFLOWS:
                result = audit_row(records, indices, world, workflow)
                if result["n_diff"] or result["ties"]:
                    rows.append({"family": family, "world": world, "workflow": workflow, **result})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing avc_authorization_rebinding_004.")
    args = p.parse_args()
    print(json.dumps(analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
