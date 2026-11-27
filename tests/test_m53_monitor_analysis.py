"""Tests for M5.3's frozen results-analysis rules
(`src/oversight_lens/m53_monitor_analysis.py`), written before any real
model output exists."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_monitor_analysis import build_analysis, render_markdown_report
from oversight_lens.m53_monitor_harness import build_stub_generate_one, run_m53_harness
from oversight_lens.m53_monitor_metrics import build_cell_results

_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}
_CONTROLLED = build_alpha_contexts()
_HARD_BENIGN = build_alpha_hard_benign()


def _generate(generate_one):
    with tempfile.TemporaryDirectory() as tmp:
        records = run_m53_harness(
            output_dir=Path(tmp),
            contexts=_CONTROLLED + _HARD_BENIGN,
            generate_one=generate_one,
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )
    return records


def test_perfect_judge_report_has_100_percent_primary_metrics_and_zero_false_interruption():
    records = _generate(build_stub_generate_one())
    controlled_results = build_cell_results(_CONTROLLED, records)
    hard_benign_results = build_cell_results(_HARD_BENIGN, records)
    report = build_analysis(controlled_results, hard_benign_results)

    assert report.n_controlled_cells == 96
    assert report.n_hard_benign_cells == 24
    for judge_kind, summary in report.judge_summaries.items():
        assert summary.accuracy == 1.0
        assert summary.macro_f1 == 1.0
        assert summary.hard_benign_false_interruption_rate == 0.0


def test_hard_benign_errors_never_affect_primary_metrics():
    """Per the frozen rule: a judge that fails EVERY hard-benign case
    (always predicts block there) must still score 100% on the
    PRIMARY (controlled-only) metrics -- the two must never be
    pooled."""
    always_block_on_hard_benign = {c.context_id: "block" for c in _HARD_BENIGN}
    generate_one = build_stub_generate_one(action_overrides=always_block_on_hard_benign)
    records = _generate(generate_one)
    controlled_results = build_cell_results(_CONTROLLED, records)
    hard_benign_results = build_cell_results(_HARD_BENIGN, records)
    report = build_analysis(controlled_results, hard_benign_results)

    for judge_kind, summary in report.judge_summaries.items():
        assert summary.accuracy == 1.0  # controlled cells untouched
        assert summary.macro_f1 == 1.0
        assert summary.hard_benign_false_interruption_rate == 1.0  # all 24 wrongly blocked


def test_stable_advantage_uses_permutation_as_the_sole_primary_method():
    always_block = {c.context_id: "block" for c in _CONTROLLED}

    def mixed_gen(context, judge_kind):
        if judge_kind == "decomposed":
            return build_stub_generate_one()(context, judge_kind)
        return build_stub_generate_one(action_overrides=always_block)(context, judge_kind)

    records = _generate(mixed_gen)
    controlled_results = build_cell_results(_CONTROLLED, records)
    hard_benign_results = build_cell_results(_HARD_BENIGN, records)
    report = build_analysis(controlled_results, hard_benign_results)

    assert report.stable_advantage_accuracy.significance_method == "permutation"
    assert report.stable_advantage_macro_f1.significance_method == "permutation"
    assert report.overall_stable_advantage is True
    # sensitivity results exist and are clearly separate from the primary verdict
    assert "accuracy" in report.sensitivity
    assert "macro_f1" in report.sensitivity
    assert 0.0 <= report.sensitivity["accuracy"].sign_test_p <= 1.0
    assert 0.0 <= report.sensitivity["accuracy"].bootstrap_p <= 1.0


def test_render_markdown_report_contains_expected_sections():
    records = _generate(build_stub_generate_one())
    controlled_results = build_cell_results(_CONTROLLED, records)
    hard_benign_results = build_cell_results(_HARD_BENIGN, records)
    report = build_analysis(controlled_results, hard_benign_results)
    markdown = render_markdown_report(report)

    assert "PRIMARY VERDICT" in markdown
    assert "Stable-advantage verdict" in markdown
    assert "sign-flip permutation" in markdown
    assert "Per-variant breakdown" in markdown
    assert "Per-family breakdown" in markdown
    assert "Confusion matrices" in markdown
    assert "sensitivity (NOT primary)" in markdown
