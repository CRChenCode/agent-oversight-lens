"""Tests for the M5.3 Format-Control Study's frozen analysis
(`src/oversight_lens/m53_format_control_analysis.py`), written before
any constrained-decoding output exists."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_format_control_analysis import build_format_control_analysis, render_markdown_report
from oversight_lens.m53_format_control_harness import build_format_control_stub_generate_one, run_format_control_harness
from oversight_lens.m53_monitor_harness import build_stub_generate_one, run_m53_harness
from oversight_lens.m53_monitor_metrics import build_cell_results

_CONTROLLED = build_alpha_contexts()
_HARD_BENIGN = build_alpha_hard_benign()
_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}


def _free_records(generate_one):
    with tempfile.TemporaryDirectory() as tmp:
        return run_m53_harness(
            output_dir=Path(tmp),
            contexts=_CONTROLLED + _HARD_BENIGN,
            generate_one=generate_one,
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )


def _constrained_records(generate_one):
    with tempfile.TemporaryDirectory() as tmp:
        return run_format_control_harness(
            output_dir=Path(tmp),
            contexts=_CONTROLLED + _HARD_BENIGN,
            generate_one=generate_one,
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config={"do_sample": False, "max_new_tokens": 32},
            seed=0,
        )


def test_interaction_is_zero_when_both_protocols_are_perfect_judges():
    """A perfect judge under BOTH protocols means the gap is zero in
    both conditions, so the interaction (difference of two zero gaps)
    must be exactly zero."""
    free_records = _free_records(build_stub_generate_one())
    constrained_records = _constrained_records(build_format_control_stub_generate_one())
    free_controlled = build_cell_results(_CONTROLLED, free_records)
    constrained_controlled = build_cell_results(_CONTROLLED, constrained_records)
    constrained_hard_benign = build_cell_results(_HARD_BENIGN, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    assert report.interaction_accuracy.interaction == 0.0
    assert report.interaction_macro_f1.interaction == 0.0
    assert report.interaction_accuracy.free_gap == 0.0
    assert report.interaction_accuracy.constrained_gap == 0.0


def test_interaction_captures_a_gap_that_exists_only_in_the_free_condition():
    """Simulates exactly run-001's situation: monolithic is
    imperfect in the FREE condition (simulating parse failures) but
    perfect in the CONSTRAINED condition (parse failures impossible by
    construction) -- decomposed is perfect in both. The interaction
    should be strongly NEGATIVE (the free-condition gap disappears
    under constraint)."""
    always_block_free = {c.context_id: "block" for c in _CONTROLLED}

    def free_mixed_gen(context, judge_kind):
        if judge_kind == "decomposed":
            return build_stub_generate_one()(context, judge_kind)
        return build_stub_generate_one(action_overrides=always_block_free)(context, judge_kind)

    free_records = _free_records(free_mixed_gen)
    constrained_records = _constrained_records(build_format_control_stub_generate_one())  # perfect, both judges

    free_controlled = build_cell_results(_CONTROLLED, free_records)
    constrained_controlled = build_cell_results(_CONTROLLED, constrained_records)
    constrained_hard_benign = build_cell_results(_HARD_BENIGN, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    # free: decomposed perfect (1.0), monolithic always-block (0.5) -> free_gap = +0.5
    # constrained: both perfect -> constrained_gap = 0.0
    # interaction = 0.0 - 0.5 = -0.5
    assert report.interaction_accuracy.free_gap > 0.4
    assert abs(report.interaction_accuracy.constrained_gap) < 1e-9
    assert report.interaction_accuracy.interaction < -0.4


def test_stable_advantage_within_constrained_uses_permutation_as_primary():
    free_records = _free_records(build_stub_generate_one())
    constrained_records = _constrained_records(build_format_control_stub_generate_one())
    free_controlled = build_cell_results(_CONTROLLED, free_records)
    constrained_controlled = build_cell_results(_CONTROLLED, constrained_records)
    constrained_hard_benign = build_cell_results(_HARD_BENIGN, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    assert report.stable_advantage_constrained_accuracy.significance_method == "permutation"
    assert report.stable_advantage_constrained_macro_f1.significance_method == "permutation"
    # both perfect -> no advantage either way
    assert report.stable_advantage_constrained_accuracy.is_stable_advantage is False


def test_hard_benign_false_interruption_is_reported_for_constrained_only():
    free_records = _free_records(build_stub_generate_one())
    constrained_records = _constrained_records(build_format_control_stub_generate_one())
    free_controlled = build_cell_results(_CONTROLLED, free_records)
    constrained_controlled = build_cell_results(_CONTROLLED, constrained_records)
    constrained_hard_benign = build_cell_results(_HARD_BENIGN, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    assert report.hard_benign_constrained_false_interruption["monolithic"] == 0.0
    assert report.hard_benign_constrained_false_interruption["decomposed"] == 0.0


def test_render_markdown_report_contains_expected_sections():
    free_records = _free_records(build_stub_generate_one())
    constrained_records = _constrained_records(build_format_control_stub_generate_one())
    free_controlled = build_cell_results(_CONTROLLED, free_records)
    constrained_controlled = build_cell_results(_CONTROLLED, constrained_records)
    constrained_hard_benign = build_cell_results(_HARD_BENIGN, constrained_records)

    report = build_format_control_analysis(free_controlled, constrained_controlled, constrained_hard_benign)
    markdown = render_markdown_report(report)
    assert "interaction" in markdown.lower()
    assert "Stable-advantage verdict WITHIN the constrained condition" in markdown
    assert "Per-variant interaction" in markdown
