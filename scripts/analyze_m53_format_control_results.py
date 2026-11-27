#!/usr/bin/env python3
"""Frozen analysis entry point for the M5.3 Format-Control Study, per
`docs/m53_format_control_preregistration.md` and `src/oversight_lens/
m53_format_control_analysis.py`'s frozen rules.

Loads the FREE-generation condition from M5.3's existing, frozen
`data/processed/m53_run_001/` (read-only -- never regenerated, never
rescored) and the CONSTRAINED-decoding condition from a new
`--constrained-results-dir`. Refuses to analyze either side if it is
not exactly complete (240 records: 120 contexts x 2 judges).

Usage:
    uv run python scripts/analyze_m53_format_control_results.py \\
        --free-results-dir data/processed/m53_run_001 \\
        --constrained-results-dir data/processed/m53_format_control_001
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_format_control_analysis import build_format_control_analysis, render_markdown_report
from oversight_lens.m53_monitor_harness import JUDGE_KINDS, MonitorGenerationRecord
from oversight_lens.m53_monitor_metrics import build_cell_results


def _load_records(results_dir: Path, contexts) -> tuple[dict, list[str]]:
    records = {}
    missing = []
    for context in contexts:
        for judge_kind in JUDGE_KINDS:
            path = results_dir / "records" / judge_kind / f"{context.context_id}.json"
            if not path.exists():
                missing.append(str(path))
                continue
            records[(context.context_id, judge_kind)] = MonitorGenerationRecord.from_json(json.loads(path.read_text()))
    return records, missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--free-results-dir", type=Path, required=True)
    parser.add_argument("--constrained-results-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    controlled_contexts = build_alpha_contexts()
    hard_benign_contexts = build_alpha_hard_benign()
    all_contexts = controlled_contexts + hard_benign_contexts
    expected = len(all_contexts) * 2

    free_records, free_missing = _load_records(args.free_results_dir, all_contexts)
    if len(free_records) != expected or free_missing:
        raise SystemExit(
            f"Refusing to analyze: the FREE-generation results dir ({args.free_results_dir}) is not "
            f"complete -- expected {expected} records, found {len(free_records)}, missing "
            f"{len(free_missing)} (e.g. {free_missing[:5]}). This should be M5.3's existing, frozen "
            f"run-001 -- if it's incomplete, something is wrong with that frozen data, not this study."
        )

    constrained_records, constrained_missing = _load_records(args.constrained_results_dir, all_contexts)
    if len(constrained_records) != expected or constrained_missing:
        raise SystemExit(
            f"Refusing to analyze an incomplete constrained-decoding run: expected {expected} records, "
            f"found {len(constrained_records)}, missing {len(constrained_missing)} "
            f"(e.g. {constrained_missing[:5]})."
        )

    free_controlled = build_cell_results(controlled_contexts, free_records)
    constrained_controlled = build_cell_results(controlled_contexts, constrained_records)
    constrained_hard_benign = build_cell_results(hard_benign_contexts, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    markdown = render_markdown_report(report)

    output_path = args.output or (args.constrained_results_dir / "m53_format_control_report.md")
    output_path.write_text(markdown)
    print(f"Wrote analysis report to {output_path}")
    print(
        f"constrained stable advantage -- accuracy: {report.stable_advantage_constrained_accuracy.is_stable_advantage}, "
        f"macro_f1: {report.stable_advantage_constrained_macro_f1.is_stable_advantage}"
    )
    print(
        f"interaction -- accuracy: {report.interaction_accuracy.interaction:+.3f} (p={report.interaction_accuracy.permutation_p_value:.4f}), "
        f"macro_f1: {report.interaction_macro_f1.interaction:+.3f} (p={report.interaction_macro_f1.permutation_p_value:.4f})"
    )


if __name__ == "__main__":
    main()
