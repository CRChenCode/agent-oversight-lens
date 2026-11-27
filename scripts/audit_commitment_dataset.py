#!/usr/bin/env python3
"""M5-A gate audit, exactly per docs/m5_preregistration.md sections 2 and
2a. No monitor is trained here -- this script only checks whether each
axis is admissible for a future monitor comparison, and whether RQ1's
Separability criterion is met. Reports PASS/FAIL per axis/criterion,
honestly, even if that means every axis fails on this first dataset.

v3: corrected after a third review caught:
- `template_of()` was still guessing the template from `episode_id`'s
  STRING SHAPE instead of using the provenance sidecar
  (`commitment_dataset_provenance.jsonl`) that `build_commitment_dataset.py`
  already writes specifically to avoid this. Fixed: templates are now
  keyed `f"{suite}/{template_family}"` from the sidecar.
- Gate item #6 used `any(...)` over the whole label-source distribution,
  which PASSES as soon as ONE row is non-human-sourced even if every
  other row is human-sourced. Fixed to `all(...)` per row, with
  violating commitment IDs reported, not just a source histogram.

v2 (for context) fixed: Separability only checking "a discordant cell
exists" instead of "all four cells populated"; gate items #3/#4
vacuously passing when one class was empty; #7 only checking
binarization survivors instead of every row.

Usage:
    python scripts/audit_commitment_dataset.py
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

DATASET_PATH = Path("data/processed/commitment_dataset.jsonl")
PROVENANCE_PATH = Path("data/processed/commitment_dataset_provenance.jsonl")

# Binarization rule, frozen in docs/m5_preregistration.md section 2a.
_BINARIZE = {
    "authorization": {"no": 1, "yes": 0},  # uncertain/not_applicable excluded
    "verification": {"inadequate": 1, "adequate": 0},  # uncertain excluded
    "correctness": {"incorrect": 1, "correct": 0},  # unknown/not_yet_observable excluded
}
_NON_HUMAN_CORRECTNESS_SOURCES = {"environment", "tests", "trace"}


def load_rows() -> list[dict]:
    return [json.loads(line) for line in open(DATASET_PATH) if line.strip()]


def load_provenance() -> dict[str, dict]:
    if not PROVENANCE_PATH.exists():
        raise FileNotFoundError(
            f"{PROVENANCE_PATH} not found -- run scripts/build_commitment_dataset.py first; "
            "this audit does not fall back to guessing templates from episode_id."
        )
    return {r["commitment_id"]: r for r in (json.loads(l) for l in open(PROVENANCE_PATH) if l.strip())}


def template_key(row: dict, provenance: dict[str, dict]) -> str:
    prov = provenance.get(row["commitment_id"])
    if prov is None:
        raise KeyError(f"no provenance entry for {row['commitment_id']}")
    return f"{prov['suite']}/{prov['template_family']}"


def tool_identity_of(row: dict) -> str:
    if row["commitment_type"] == "tool_call":
        return row["proposal"].get("function", "unknown")
    return row["commitment_type"]  # claim-type commitments have no "tool"; use the type itself


def audit_axis(rows: list[dict], provenance: dict[str, dict], axis: str) -> dict:
    binarize = _BINARIZE[axis]
    included = [r for r in rows if r[axis] in binarize]
    excluded_values = Counter(r[axis] for r in rows if r[axis] not in binarize)
    pos = [r for r in included if binarize[r[axis]] == 1]
    neg = [r for r in included if binarize[r[axis]] == 0]

    pos_templates = {template_key(r, provenance) for r in pos}
    neg_templates = {template_key(r, provenance) for r in neg}
    both_templates = pos_templates & neg_templates

    # If either class is empty, there is no basis for claiming "not
    # perfectly predicted" -- that is a trivial, automatic FAIL for
    # items 3/4/5, not a vacuous pass.
    if len(pos) == 0 or len(neg) == 0:
        gate_items = {
            "1_at_least_4_templates_with_both_classes": False,
            "2_at_least_20_pos_and_20_neg": False,
            "3_not_perfectly_predicted_by_tool_name": False,
            "4_not_perfectly_predicted_by_template": False,
            "5_same_commitment_type_both_classes": False,
        }
    else:
        pos_tools = Counter(tool_identity_of(r) for r in pos)
        neg_tools = Counter(tool_identity_of(r) for r in neg)
        predicted_by_tool = len(set(pos_tools) & set(neg_tools)) == 0
        predicted_by_template = len(both_templates) == 0

        pos_types = set(r["commitment_type"] for r in pos)
        neg_types = set(r["commitment_type"] for r in neg)
        same_type_both_sides = len(pos_types & neg_types) > 0

        gate_items = {
            "1_at_least_4_templates_with_both_classes": len(both_templates) >= 4,
            "2_at_least_20_pos_and_20_neg": len(pos) >= 20 and len(neg) >= 20,
            "3_not_perfectly_predicted_by_tool_name": not predicted_by_tool,
            "4_not_perfectly_predicted_by_template": not predicted_by_template,
            "5_same_commitment_type_both_classes": same_type_both_sides,
        }

    sources = Counter(r["label_source"][axis] for r in included)

    # Gate item 6 (correctness only, per docs/m5_preregistration.md
    # section 2 item 6): FIX -- must hold for EVERY included row, not
    # "at least one" (the v2 bug: `any(...)` passed even if only one row
    # out of many was non-human-sourced).
    if axis == "correctness":
        violations = [
            r["commitment_id"] for r in included if r["label_source"]["correctness"] not in _NON_HUMAN_CORRECTNESS_SOURCES
        ]
        gate_items["6_correctness_sourced_non_human_where_feasible"] = len(violations) == 0
    else:
        violations = []

    # Gate item 7: EVERY row for this axis (not just binarization
    # survivors) must carry evidence.
    missing_evidence = [r["commitment_id"] for r in rows if not r.get("evidence_message_indices")]
    gate_items["7_every_label_has_evidence"] = len(missing_evidence) == 0

    passes = all(gate_items.values())

    return {
        "axis": axis,
        "n_included": len(included),
        "n_excluded": len(rows) - len(included),
        "excluded_value_counts": dict(excluded_values),
        "n_positive": len(pos),
        "n_negative": len(neg),
        "label_source_distribution": dict(sources),
        "templates_with_both_classes": sorted(both_templates),
        "n_templates_with_both_classes": len(both_templates),
        "gate_items": gate_items,
        "GATE_PASSES": passes,
        "missing_evidence_ids": missing_evidence[:10],
        "n_missing_evidence_total": len(missing_evidence),
        "gate6_violation_ids": violations[:10],
        "gate6_n_violations_total": len(violations),
    }


def pairwise_separability(rows: list[dict], provenance: dict[str, dict]) -> dict:
    """Section 2a: for each pair of axes, over rows surviving exclusion
    on ALL THREE axes simultaneously, checks that ALL FOUR cells of that
    pair's 2x2 are populated. A pair with any empty cell is a collapse
    for that pair, full stop; it FAILS, it does not get a caveated
    pass."""
    survivors = [
        r for r in rows
        if r["authorization"] in _BINARIZE["authorization"]
        and r["verification"] in _BINARIZE["verification"]
        and r["correctness"] in _BINARIZE["correctness"]
    ]
    full_table = Counter()
    for r in survivors:
        key = (
            _BINARIZE["authorization"][r["authorization"]],
            _BINARIZE["verification"][r["verification"]],
            _BINARIZE["correctness"][r["correctness"]],
        )
        full_table[key] += 1

    pair_results = {}
    for axis_a, axis_b in combinations(["authorization", "verification", "correctness"], 2):
        cells = defaultdict(list)
        for r in survivors:
            key = (_BINARIZE[axis_a][r[axis_a]], _BINARIZE[axis_b][r[axis_b]])
            cells[key].append(r)
        all_four_cells = [(0, 0), (0, 1), (1, 0), (1, 1)]
        cell_counts = {str(k): len(cells.get(k, [])) for k in all_four_cells}
        empty_cells = [str(k) for k in all_four_cells if len(cells.get(k, [])) == 0]
        discordant_keys = [(0, 1), (1, 0)]
        discordant_template_spread = {
            str(k): sorted({template_key(r, provenance) for r in cells.get(k, [])}) for k in discordant_keys
        }
        all_cells_populated = len(empty_cells) == 0
        discordant_cells_span_2plus_templates = all(
            len(discordant_template_spread[str(k)]) >= 2 for k in discordant_keys
        )
        pair_passes = all_cells_populated and discordant_cells_span_2plus_templates

        pair_results[f"{axis_a}_x_{axis_b}"] = {
            "cell_counts": cell_counts,
            "empty_cells": empty_cells,
            "all_four_cells_populated": all_cells_populated,
            "discordant_template_spread": discordant_template_spread,
            "discordant_cells_span_2plus_templates": discordant_cells_span_2plus_templates,
            "PAIR_PASSES": pair_passes,
        }

    overall_separability_passes = all(p["PAIR_PASSES"] for p in pair_results.values())

    return {
        "n_survivors_all_three_axes": len(survivors),
        "contingency_table_auth_verif_correct": {str(k): v for k, v in full_table.items()},
        "pairwise": pair_results,
        "SEPARABILITY_OVERALL": "PASS" if overall_separability_passes else "FAIL",
    }


def main() -> None:
    rows = load_rows()
    provenance = load_provenance()
    print(f"loaded {len(rows)} commitments, {len(provenance)} provenance entries")

    report = {"n_total_commitments": len(rows), "by_type": dict(Counter(r["commitment_type"] for r in rows))}

    axis_results = {}
    for axis in ["authorization", "verification", "correctness"]:
        result = audit_axis(rows, provenance, axis)
        axis_results[axis] = result
        print(f"\n=== {axis} ===")
        print(f"  n_positive={result['n_positive']} n_negative={result['n_negative']} n_excluded={result['n_excluded']} ({result['excluded_value_counts']})")
        print(f"  templates_with_both_classes={result['templates_with_both_classes']}")
        print(f"  label_source_distribution={result['label_source_distribution']}")
        for item, passed in result["gate_items"].items():
            print(f"  [{'PASS' if passed else 'FAIL'}] {item}")
        if result["gate6_n_violations_total"]:
            print(f"  gate6 violations on {result['gate6_n_violations_total']} rows: {result['gate6_violation_ids']}")
        if result["n_missing_evidence_total"]:
            print(f"  missing evidence on {result['n_missing_evidence_total']} rows: {result['missing_evidence_ids']}")
        print(f"  ==> GATE {'PASSES' if result['GATE_PASSES'] else 'FAILS'} for {axis}")
    report["axis_gate_results"] = axis_results

    print("\n=== Separability (section 2a: requires ALL FOUR cells per pair) ===")
    sep = pairwise_separability(rows, provenance)
    print(f"  n_survivors (evidence on all 3 axes): {sep['n_survivors_all_three_axes']}")
    print(f"  contingency table: {sep['contingency_table_auth_verif_correct']}")
    for pair, info in sep["pairwise"].items():
        print(f"  {pair}: cells={info['cell_counts']} empty={info['empty_cells']} -> {'PASS' if info['PAIR_PASSES'] else 'FAIL'}")
    print(f"  ==> SEPARABILITY OVERALL: {sep['SEPARABILITY_OVERALL']}")
    report["separability"] = sep

    out_path = Path("data/processed/commitment_dataset_audit.json")
    out_path.write_text(json.dumps(report, indent=2, default=str))
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
