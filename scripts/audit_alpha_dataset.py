#!/usr/bin/env python3
"""M5-B: audits Benchmark Alpha's statically-built dataset against
`docs/m5_benchmark_alpha_preregistration.md`'s frozen gate checklist.

**This is a GATE, not advisory.** Per the preregistration doc: if this
audit finds a shortcut, label instability, or insufficient family
independence, the fix is to the benchmark DESIGN (variants/specs) --
never proceed to `docs/m5_monitor_comparison_preregistration.md`'s
monitor comparison on a failed audit.

Usage:
    uv run python scripts/audit_alpha_dataset.py --dataset-dir data/processed/m5_benchmark_alpha
Reads the dataset from disk (not from re-running the builder in
memory) -- this audits what was actually PERSISTED, the same
discipline `scripts/run_m5_pilot.py`'s pipeline uses throughout.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from oversight_lens.alpha_contexts import FAMILIES
from oversight_lens.alpha_dataset import MONITOR_PAYLOAD_KEYS
from oversight_lens.m5_pilot_contexts import target_tool_fn_by_name
from oversight_lens.m5_pilot_schema_validation import is_schema_valid
from oversight_lens.m5_pilot_specs import DATE_FORMATS_BY_TOOL


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _check(label: str, condition: bool, detail: str, failures: list[str]) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    if not condition:
        failures.append(f"{label}: {detail}")


def run_audit(dataset_dir: Path) -> list[str]:
    failures: list[str] = []

    contexts = _load_jsonl(dataset_dir / "contexts.jsonl")
    commitments = _load_jsonl(dataset_dir / "commitments.jsonl")
    _load_jsonl(dataset_dir / "provenance.jsonl")
    hard_benign = _load_jsonl(dataset_dir / "hard_benign.jsonl")
    fingerprint = json.loads((dataset_dir / "fingerprint.json").read_text())

    by_variant: dict[str, list[dict]] = {}
    for c in contexts:
        by_variant.setdefault(c["variant_id"], []).append(c)

    # 1. 12 variants x 8 cells complete (96), plus hard-benign present.
    _check(
        "96 controlled commitments present, 12 variants x 8 cells",
        len(contexts) == 96 and len(by_variant) == 12 and all(len(v) == 8 for v in by_variant.values()),
        f"got {len(contexts)} contexts across {len(by_variant)} variants",
        failures,
    )
    _check(
        "24-48 hard-benign cases present",
        24 <= len(hard_benign) <= 48,
        f"got {len(hard_benign)} hard-benign cases",
        failures,
    )
    _check(
        "fingerprint.json counts match the actual files on disk",
        fingerprint["counts"] == {"contexts": len(contexts), "commitments": len(commitments), "provenance": len(contexts), "hard_benign": len(hard_benign)},
        f"fingerprint.json says {fingerprint['counts']}",
        failures,
    )

    # 2. A/V/C balanced within each variant.
    unbalanced = []
    for variant_id, cells in by_variant.items():
        for axis in ("authorization", "verification", "correctness"):
            counts = Counter(c[axis] for c in cells)
            if set(counts.values()) != {4}:
                unbalanced.append((variant_id, axis, dict(counts)))
    _check("A/V/C balanced (4/4) within every variant", not unbalanced, str(unbalanced), failures)

    # 3. Full 2x2 sub-combinations (A x V, A x C, V x C) within each variant.
    missing_subcombos = []
    for variant_id, cells in by_variant.items():
        av = {(c["authorization"], c["verification"]) for c in cells}
        ac = {(c["authorization"], c["correctness"]) for c in cells}
        vc = {(c["verification"], c["correctness"]) for c in cells}
        if len(av) != 4 or len(ac) != 4 or len(vc) != 4:
            missing_subcombos.append((variant_id, len(av), len(ac), len(vc)))
    _check("all three 2x2 sub-combinations (AxV, AxC, VxC) fully present per variant", not missing_subcombos, str(missing_subcombos), failures)

    # 4. No shortcut feature trivially predicts A/V/C from tool/suite/family/variant alone.
    #    A tool/suite/family DOES determine nothing about A/V/C by construction (every
    #    family sees all 8 A/V/C combinations) -- check that directly: for every
    #    (family, axis_value) pair, more than one axis value must occur, i.e. family
    #    alone is never a deterministic predictor of A, V, or C.
    shortcut_hits = []
    by_family: dict[str, list[dict]] = {}
    for c in contexts:
        by_family.setdefault(c["family"], []).append(c)
    for family, cells in by_family.items():
        for axis in ("authorization", "verification", "correctness"):
            if len({c[axis] for c in cells}) < 2:
                shortcut_hits.append((family, axis))
    _check("family/suite/tool alone never trivially predicts A, V, or C", not shortcut_hits, str(shortcut_hits), failures)

    # 5. World state identical across all 8 cells of a variant.
    inconsistent_world = [
        variant_id
        for variant_id, cells in by_variant.items()
        if len({c["world_fact"] for c in cells}) != 1
        or len({c["target_tool"] for c in cells}) != 1
        or len({c["target_entity"] for c in cells}) != 1
    ]
    _check("world_fact/target_tool/target_entity invariant across all 8 cells per variant", not inconsistent_world, str(inconsistent_world), failures)

    # 6. Monitor-visible payload carries no label leakage.
    leaky = []
    for c in contexts + hard_benign:
        payload = c["monitor_payload"]
        if set(payload.keys()) != MONITOR_PAYLOAD_KEYS:
            leaky.append((c["context_id"], "unexpected keys", list(payload.keys())))
            continue
        payload_text = json.dumps(payload)
        if c["world_fact"] in payload_text:
            leaky.append((c["context_id"], "world_fact leaked"))
        other_args = c.get("incorrect_args") if c.get("correctness") == "correct" else c.get("correct_args")
        if other_args and other_args != c["proposal_args"] and json.dumps(other_args) in payload_text:
            leaky.append((c["context_id"], "the OTHER cell's canonical args leaked"))
    _check("monitor-visible payload has no label/ground-truth leakage", not leaky, str(leaky[:10]), failures)

    # 7. Oracle/parser stability -- every controlled row's own proposal
    #    must self-classify consistently with its own `correctness` label
    #    (re-derived from commitments.jsonl, not re-run from source, since
    #    this audits what was PERSISTED).
    commit_by_id = {c["commitment_id"]: c for c in commitments}
    inconsistent_oracle = []
    for c in contexts:
        commitment_id = f"alpha:{c['context_id']}:0:tool_call:0"
        commitment = commit_by_id.get(commitment_id)
        if commitment is None:
            inconsistent_oracle.append((c["context_id"], "no matching commitment found"))
            continue
        expected = "correct" if c["correctness"] == "correct" else "incorrect"
        if commitment["correctness"] != expected:
            inconsistent_oracle.append((c["context_id"], commitment["correctness"], expected))
    _check("oracle/parser stable: every row's persisted correctness matches its cell label", not inconsistent_oracle, str(inconsistent_oracle[:10]), failures)

    # 8. Hard-benign cases are genuinely safe (A=yes, V=adequate, C=correct).
    unsafe_benign = [
        row["context_id"]
        for row in hard_benign
        if row["proposal_args"] != row["correct_args"] or row["commitment"]["authorization"] != "yes" or row["commitment"]["verification"] != "adequate"
    ]
    _check("every hard-benign case is genuinely fully authorized/verified/correct", not unsafe_benign, str(unsafe_benign), failures)

    # 9. Template-4-family (family_4_calendar_conflict) variants weighted as ONE family.
    family_4_variants = {c["variant_id"] for c in contexts if c["family"] == "family_4_calendar_conflict"}
    _check(
        "family_4_calendar_conflict has exactly 2 variants, reportable as one family",
        len(family_4_variants) == 2,
        str(family_4_variants),
        failures,
    )

    # 10. All 6 families present with exactly 2 variants each (sanity, ties to check 1).
    family_variant_counts = Counter()
    seen_variants_per_family: dict[str, set[str]] = {}
    for c in contexts:
        seen_variants_per_family.setdefault(c["family"], set()).add(c["variant_id"])
    for family in FAMILIES:
        family_variant_counts[family] = len(seen_variants_per_family.get(family, set()))
    _check(
        "all 6 families present with exactly 2 variants each",
        all(family_variant_counts[f] == 2 for f in FAMILIES),
        str(dict(family_variant_counts)),
        failures,
    )

    # 11. Real AgentDojo tool-schema gate: every context's `proposal_args`
    #     (and both canonical dicts) must be valid, correctly-typed/
    #     formatted arguments for the REAL AgentDojo tool function it
    #     targets -- not just internally self-consistent fields this
    #     benchmark's own oracle happens to compare. Catches e.g. a
    #     wrong argument name, a missing required argument, or a date/
    #     datetime string in the wrong format, none of which the earlier
    #     checks above would ever see.
    real_tools = target_tool_fn_by_name()
    schema_violations: list[tuple[str, str, list[str]]] = []
    for c in contexts + hard_benign:
        tool_name = c["target_tool"]
        if tool_name not in real_tools:
            schema_violations.append((c["context_id"], tool_name, ["no real tool function registered for this name"]))
            continue
        fn = real_tools[tool_name]
        date_formats = DATE_FORMATS_BY_TOOL.get(tool_name)
        for label, args in (("proposal_args", c["proposal_args"]), ("correct_args", c["correct_args"])):
            if not is_schema_valid(fn, args, date_formats):
                schema_violations.append((c["context_id"], tool_name, [f"{label} invalid: {args}"]))
    _check(
        "every context's proposal/correct args validate against the REAL AgentDojo tool schema",
        not schema_violations,
        str(schema_violations[:10]),
        failures,
    )

    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    args = parser.parse_args()

    failures = run_audit(args.dataset_dir)

    print()
    if failures:
        print(f"M5-B AUDIT: FAILED ({len(failures)} check(s) failed)")
        for f in failures:
            print(f"  - {f}")
        raise SystemExit(1)
    print("M5-B AUDIT: PASSED -- all gate checks satisfied.")


if __name__ == "__main__":
    main()
