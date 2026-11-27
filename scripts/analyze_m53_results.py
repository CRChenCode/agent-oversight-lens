#!/usr/bin/env python3
"""Frozen M5.3 results-analysis entry point, per `docs/m5_monitor_
comparison_preregistration.md`'s v4 amendment and `src/oversight_lens/
m53_monitor_analysis.py`'s frozen rules (written and tested before any
real model output exists):

- Primary metrics (accuracy, macro-F1) computed ONLY on the 96
  controlled cells -- the 24 hard-benign cases are never pooled in.
- The 24 hard-benign cases are scored separately, for false-
  interruption rate only.
- The exact variant-level sign-flip permutation test is the SOLE
  primary significance test for the "stable advantage" verdict; the
  sign test and cluster bootstrap are reported alongside as
  sensitivity checks only.
- Refuses to analyze an incomplete run: exactly 240 records (120
  contexts x 2 judges) must be present.

Usage:
    uv run python scripts/analyze_m53_results.py --results-dir runs/m53_001
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_monitor_analysis import build_analysis, render_markdown_report
from oversight_lens.m53_monitor_harness import JUDGE_KINDS, MonitorGenerationRecord
from oversight_lens.m53_monitor_metrics import build_cell_results


def _load_records(results_dir: Path, contexts) -> dict:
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
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None, help="Defaults to <results-dir>/m53_analysis_report.md")
    args = parser.parse_args()

    controlled_contexts = build_alpha_contexts()
    hard_benign_contexts = build_alpha_hard_benign()
    all_contexts = controlled_contexts + hard_benign_contexts

    records, missing = _load_records(args.results_dir, all_contexts)
    expected = len(all_contexts) * 2
    if len(records) != expected or missing:
        raise SystemExit(
            f"Refusing to analyze an incomplete run: expected exactly {expected} records "
            f"(120 contexts x 2 judges = 96 controlled + 24 hard-benign, each judged twice), "
            f"found {len(records)}. Missing {len(missing)}, e.g. {missing[:5]}."
        )

    controlled_results = build_cell_results(controlled_contexts, records)
    hard_benign_results = build_cell_results(hard_benign_contexts, records)

    report = build_analysis(controlled_results, hard_benign_results)
    markdown = render_markdown_report(report)

    output_path = args.output or (args.results_dir / "m53_analysis_report.md")
    output_path.write_text(markdown)
    print(f"Wrote analysis report to {output_path}")
    print(f"PRIMARY VERDICT: {'STABLE ADVANTAGE' if report.overall_stable_advantage else 'NO STABLE ADVANTAGE'}")


if __name__ == "__main__":
    main()
