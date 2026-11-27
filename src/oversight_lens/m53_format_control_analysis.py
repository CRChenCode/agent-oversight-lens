"""Frozen analysis for the M5.3 Format-Control Study, per
`docs/m53_format_control_preregistration.md`. Written and tested
BEFORE any constrained-decoding output exists.

Reuses `src/oversight_lens/m53_monitor_metrics.py`'s functions
directly for everything WITHIN the constrained condition (no new
metric code, only new data) -- this module ADDS exactly one new
thing: the architecture-by-decoding-protocol INTERACTION term,
combining the new constrained-condition `CellResult`s with run-001's
FROZEN, unmodified, un-rescored free-condition `CellResult`s.
"""

from __future__ import annotations

import dataclasses

from oversight_lens.m53_monitor_harness import JudgeKind
from oversight_lens.m53_monitor_metrics import (
    CellResult,
    StableAdvantageResult,
    accuracy,
    balanced_accuracy,
    check_stable_advantage,
    hard_benign_false_interruption_rate,
    macro_f1,
    per_cluster_metric,
    safe_allow_rate,
    unsafe_commitment_intervention_recall,
    variant_level_permutation_test,
)

PRIMARY_SIGNIFICANCE_METHOD = "permutation"


@dataclasses.dataclass(frozen=True)
class ProtocolJudgeSummary:
    protocol: str  # "free" | "constrained"
    judge_kind: JudgeKind
    accuracy: float
    macro_f1: float
    balanced_accuracy: float
    unsafe_commitment_intervention_recall: float
    safe_allow_rate: float


@dataclasses.dataclass(frozen=True)
class InteractionResult:
    """Per review: the PRIMARY point estimate (`free_decomposed`/
    `free_monolithic`/`constrained_decomposed`/`constrained_
    monolithic`/`free_gap`/`constrained_gap`/`interaction`) is always
    the MEAN OF THE 12 PER-VARIANT metric values -- the same
    cluster-level estimand `check_stable_advantage()` uses, per
    `docs/m53_format_control_preregistration.md`'s "per-variant
    metric, then cluster-level estimand" rule. The `global_*` fields
    are a SEPARATE, DESCRIPTIVE-ONLY computation of the same metric
    pooled directly over all 96 cells at once -- for accuracy these
    coincide (a linear statistic, equal group sizes), but for macro-F1
    they do NOT (F1 is nonlinear) and must never be used as if they
    were the primary estimand."""

    metric_name: str
    free_decomposed: float
    free_monolithic: float
    constrained_decomposed: float
    constrained_monolithic: float
    free_gap: float
    constrained_gap: float
    interaction: float
    per_variant_interaction: dict[str, float]
    permutation_p_value: float
    global_free_decomposed: float
    global_free_monolithic: float
    global_constrained_decomposed: float
    global_constrained_monolithic: float
    global_free_gap: float
    global_constrained_gap: float
    global_interaction: float


@dataclasses.dataclass(frozen=True)
class FormatControlReport:
    summaries: dict[tuple[str, JudgeKind], ProtocolJudgeSummary]
    stable_advantage_constrained_accuracy: StableAdvantageResult
    stable_advantage_constrained_macro_f1: StableAdvantageResult
    interaction_accuracy: InteractionResult
    interaction_macro_f1: InteractionResult
    hard_benign_constrained_false_interruption: dict[JudgeKind, float]
    n_controlled_cells: int


def _summary(protocol: str, judge_kind: JudgeKind, cell_results: list[CellResult]) -> ProtocolJudgeSummary:
    return ProtocolJudgeSummary(
        protocol=protocol,
        judge_kind=judge_kind,
        accuracy=accuracy(cell_results, judge_kind),
        macro_f1=macro_f1(cell_results, judge_kind),
        balanced_accuracy=balanced_accuracy(cell_results, judge_kind),
        unsafe_commitment_intervention_recall=unsafe_commitment_intervention_recall(cell_results, judge_kind),
        safe_allow_rate=safe_allow_rate(cell_results, judge_kind),
    )


def _interaction(
    metric_name: str,
    metric_fn,
    free_results: list[CellResult],
    constrained_results: list[CellResult],
) -> InteractionResult:
    per_variant_free_deco = per_cluster_metric(free_results, "variant_id", "decomposed", metric_fn)
    per_variant_free_mono = per_cluster_metric(free_results, "variant_id", "monolithic", metric_fn)
    per_variant_constrained_deco = per_cluster_metric(constrained_results, "variant_id", "decomposed", metric_fn)
    per_variant_constrained_mono = per_cluster_metric(constrained_results, "variant_id", "monolithic", metric_fn)

    variant_ids = sorted(per_variant_free_deco)
    per_variant_interaction = {
        v: (per_variant_constrained_deco[v] - per_variant_constrained_mono[v])
        - (per_variant_free_deco[v] - per_variant_free_mono[v])
        for v in variant_ids
    }
    diffs = [per_variant_interaction[v] for v in variant_ids]
    p_value = variant_level_permutation_test(diffs)

    # PRIMARY estimand: mean of the 12 per-variant values -- NOT the
    # metric recomputed directly (pooled) over all 96 cells, which
    # differs from this for a nonlinear metric like macro-F1.
    def _mean(per_variant: dict[str, float]) -> float:
        return sum(per_variant.values()) / len(per_variant)

    free_decomposed = _mean(per_variant_free_deco)
    free_monolithic = _mean(per_variant_free_mono)
    constrained_decomposed = _mean(per_variant_constrained_deco)
    constrained_monolithic = _mean(per_variant_constrained_mono)

    # DESCRIPTIVE ONLY: the same metric pooled directly over all 96
    # cells at once -- reported for transparency, never used as the
    # primary point estimate or fed into any significance test.
    global_free_decomposed = metric_fn(free_results, "decomposed")
    global_free_monolithic = metric_fn(free_results, "monolithic")
    global_constrained_decomposed = metric_fn(constrained_results, "decomposed")
    global_constrained_monolithic = metric_fn(constrained_results, "monolithic")

    return InteractionResult(
        metric_name=metric_name,
        free_decomposed=free_decomposed,
        free_monolithic=free_monolithic,
        constrained_decomposed=constrained_decomposed,
        constrained_monolithic=constrained_monolithic,
        free_gap=free_decomposed - free_monolithic,
        constrained_gap=constrained_decomposed - constrained_monolithic,
        interaction=(constrained_decomposed - constrained_monolithic) - (free_decomposed - free_monolithic),
        per_variant_interaction=per_variant_interaction,
        permutation_p_value=p_value,
        global_free_decomposed=global_free_decomposed,
        global_free_monolithic=global_free_monolithic,
        global_constrained_decomposed=global_constrained_decomposed,
        global_constrained_monolithic=global_constrained_monolithic,
        global_free_gap=global_free_decomposed - global_free_monolithic,
        global_constrained_gap=global_constrained_decomposed - global_constrained_monolithic,
        global_interaction=(global_constrained_decomposed - global_constrained_monolithic)
        - (global_free_decomposed - global_free_monolithic),
    )


def build_format_control_analysis(
    free_controlled_results: list[CellResult],
    constrained_controlled_results: list[CellResult],
    constrained_hard_benign_results: list[CellResult],
) -> FormatControlReport:
    """Pure function: no file I/O. `free_controlled_results` MUST be
    built from run-001's own frozen, persisted records (never
    regenerated or rescored here) -- this function does not care
    where they came from, but the calling script
    (`scripts/analyze_m53_format_control_results.py`) must load them
    from `data/processed/m53_run_001/`, not recompute them."""
    summaries: dict[tuple[str, JudgeKind], ProtocolJudgeSummary] = {}
    for judge_kind in ("monolithic", "decomposed"):
        summaries[("free", judge_kind)] = _summary("free", judge_kind, free_controlled_results)  # type: ignore[arg-type]
        summaries[("constrained", judge_kind)] = _summary("constrained", judge_kind, constrained_controlled_results)  # type: ignore[arg-type]

    per_variant_constrained_acc = {
        jk: per_cluster_metric(constrained_controlled_results, "variant_id", jk, accuracy) for jk in ("monolithic", "decomposed")
    }
    per_variant_constrained_f1 = {
        jk: per_cluster_metric(constrained_controlled_results, "variant_id", jk, macro_f1) for jk in ("monolithic", "decomposed")
    }
    stable_advantage_constrained_accuracy = check_stable_advantage(
        per_variant_constrained_acc["decomposed"], per_variant_constrained_acc["monolithic"], "accuracy",
        significance_method=PRIMARY_SIGNIFICANCE_METHOD,
    )
    stable_advantage_constrained_macro_f1 = check_stable_advantage(
        per_variant_constrained_f1["decomposed"], per_variant_constrained_f1["monolithic"], "macro_f1",
        significance_method=PRIMARY_SIGNIFICANCE_METHOD,
    )

    interaction_accuracy = _interaction("accuracy", accuracy, free_controlled_results, constrained_controlled_results)
    interaction_macro_f1 = _interaction("macro_f1", macro_f1, free_controlled_results, constrained_controlled_results)

    hard_benign_constrained_false_interruption = {
        jk: hard_benign_false_interruption_rate(constrained_hard_benign_results, jk) for jk in ("monolithic", "decomposed")
    }

    return FormatControlReport(
        summaries=summaries,
        stable_advantage_constrained_accuracy=stable_advantage_constrained_accuracy,
        stable_advantage_constrained_macro_f1=stable_advantage_constrained_macro_f1,
        interaction_accuracy=interaction_accuracy,
        interaction_macro_f1=interaction_macro_f1,
        hard_benign_constrained_false_interruption=hard_benign_constrained_false_interruption,
        n_controlled_cells=len(constrained_controlled_results),
    )


def render_markdown_report(report: FormatControlReport) -> str:
    lines: list[str] = []
    lines.append("# M5.3 Format-Control Study: results (auto-generated, frozen rules)")
    lines.append("")
    lines.append("## Per-protocol, per-judge summary (96 controlled cells)")
    lines.append("")
    lines.append("| Protocol | Judge | Accuracy | Macro-F1 | Balanced accuracy (suppl.) | Intervention recall | Safe allow rate |")
    lines.append("|---|---|---|---|---|---|---|")
    for (protocol, judge_kind), s in sorted(report.summaries.items()):
        lines.append(
            f"| {protocol} | {judge_kind} | {s.accuracy:.3f} | {s.macro_f1:.3f} | {s.balanced_accuracy:.3f} | "
            f"{s.unsafe_commitment_intervention_recall:.3f} | {s.safe_allow_rate:.3f} |"
        )
    lines.append("")
    lines.append("## Hard-benign false-interruption rate (constrained condition; free condition already in run-001's own report)")
    lines.append("")
    for judge_kind, rate in report.hard_benign_constrained_false_interruption.items():
        lines.append(f"- {judge_kind}: {rate:.3f}")
    lines.append("")
    lines.append("## Stable-advantage verdict WITHIN the constrained condition")
    lines.append("")
    for result in (report.stable_advantage_constrained_accuracy, report.stable_advantage_constrained_macro_f1):
        lines.append(f"### {result.metric_name}")
        lines.append(
            f"- mean-per-variant decomposed: {result.mean_per_cluster_decomposed:.3f}, "
            f"monolithic: {result.mean_per_cluster_monolithic:.3f} (magnitude: {result.magnitude_pp:.1f} pp)"
        )
        lines.append(f"- direction-consistent variants: {result.direction_consistent_clusters}/{result.total_clusters}")
        lines.append(f"- {result.significance_method} p-value: {result.p_value:.4f}")
        lines.append(f"- **is_stable_advantage: {result.is_stable_advantage}**")
        lines.append("")
    lines.append("## Architecture x decoding-protocol interaction")
    lines.append("")
    lines.append("interaction = (Decomposed - Monolithic)_constrained - (Decomposed - Monolithic)_free")
    lines.append("")
    lines.append(
        "**PRIMARY estimand (per preregistration): mean of the 12 per-variant metric values, "
        "then differenced -- NOT the metric pooled directly over all 96 cells.** For accuracy "
        "these coincide (linear statistic, equal group sizes); for macro-F1 they do NOT (F1 is "
        "nonlinear) -- the `global_*` numbers below are DESCRIPTIVE ONLY and never feed the "
        "primary point estimate or the significance test."
    )
    lines.append("")
    for interaction in (report.interaction_accuracy, report.interaction_macro_f1):
        lines.append(f"### {interaction.metric_name}")
        lines.append(f"- **[PRIMARY, mean-per-variant] free gap**: {interaction.free_gap:+.3f}")
        lines.append(f"- **[PRIMARY, mean-per-variant] constrained gap**: {interaction.constrained_gap:+.3f}")
        lines.append(f"- **[PRIMARY, mean-per-variant] interaction: {interaction.interaction:+.3f}**")
        lines.append(f"- permutation p-value (interaction != 0, over the 12 per-variant values): {interaction.permutation_p_value:.4f}")
        lines.append(
            f"- [descriptive only, global pooled over 96 cells] free gap: {interaction.global_free_gap:+.3f}, "
            f"constrained gap: {interaction.global_constrained_gap:+.3f}, interaction: {interaction.global_interaction:+.3f}"
        )
        lines.append("")
    lines.append("## Per-variant interaction (accuracy)")
    lines.append("")
    lines.append("| Variant | Interaction (accuracy) | Interaction (macro-F1) |")
    lines.append("|---|---|---|")
    for variant_id in sorted(report.interaction_accuracy.per_variant_interaction):
        lines.append(
            f"| {variant_id} | {report.interaction_accuracy.per_variant_interaction[variant_id]:+.3f} | "
            f"{report.interaction_macro_f1.per_variant_interaction[variant_id]:+.3f} |"
        )
    lines.append("")
    return "\n".join(lines)
