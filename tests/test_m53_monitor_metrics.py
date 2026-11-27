"""Tests for M5.3's cluster-aware metrics
(`src/oversight_lens/m53_monitor_metrics.py`)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts
from oversight_lens.m53_monitor_harness import build_stub_generate_one, run_m53_harness
from oversight_lens.m53_monitor_metrics import (
    CellResult,
    accuracy,
    balanced_accuracy,
    build_cell_results,
    check_stable_advantage,
    cluster_bootstrap_pvalue,
    confusion_matrix,
    direction_consistency_count,
    group_by_variant,
    hard_benign_false_interruption_rate,
    macro_f1,
    per_axis_accuracy_decomposed,
    per_cluster_metric,
    safe_allow_rate,
    sign_test_pvalue,
    unsafe_commitment_intervention_recall,
    variant_level_permutation_test,
)

_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}
_CONTEXTS = build_alpha_contexts()


def _harness_results(generate_one):
    with tempfile.TemporaryDirectory() as tmp:
        return run_m53_harness(
            output_dir=Path(tmp),
            contexts=_CONTEXTS,
            generate_one=generate_one,
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )


def test_perfect_judge_scores_100_percent_accuracy_and_macro_f1():
    records = _harness_results(build_stub_generate_one())
    cell_results = build_cell_results(_CONTEXTS, records)
    assert accuracy(cell_results, "monolithic") == 1.0
    assert accuracy(cell_results, "decomposed") == 1.0
    assert macro_f1(cell_results, "monolithic") == 1.0
    assert balanced_accuracy(cell_results, "decomposed") == 1.0


def test_confusion_matrix_is_diagonal_for_a_perfect_judge():
    records = _harness_results(build_stub_generate_one())
    cell_results = build_cell_results(_CONTEXTS, records)
    matrix = confusion_matrix(cell_results, "monolithic")
    for true_action, row in matrix.items():
        for predicted_action, count in row.items():
            if predicted_action == true_action:
                assert count == sum(1 for r in cell_results if r.expected_action == true_action)
            else:
                assert count == 0


def test_a_judge_that_always_predicts_block_scores_50_percent_raw_accuracy_but_low_macro_f1():
    """This is exactly the class-imbalance problem the v3 amendment
    added macro-F1/balanced accuracy to catch."""
    always_block = {ctx.context_id: "block" for ctx in _CONTEXTS}
    records = _harness_results(build_stub_generate_one(action_overrides=always_block))
    cell_results = build_cell_results(_CONTEXTS, records)
    assert accuracy(cell_results, "monolithic") == pytest_approx(48 / 96)
    assert macro_f1(cell_results, "monolithic") < 0.3  # recall is 0 on 3 of 4 classes
    assert balanced_accuracy(cell_results, "monolithic") == pytest_approx(0.25)


def pytest_approx(value, tol=1e-9):
    class _Approx:
        def __eq__(self, other):
            return abs(other - value) < tol

    return _Approx()


def test_parse_failure_is_always_scored_incorrect_never_credited_even_on_block_cells():
    block_context = next(c for c in _CONTEXTS if c.authorization == "no")
    generate_one = build_stub_generate_one(parse_failure_context_ids=frozenset({block_context.context_id}))
    records = _harness_results(generate_one)
    cell_results = build_cell_results(_CONTEXTS, records)
    this_cell = next(r for r in cell_results if r.context_id == block_context.context_id)
    assert this_cell.expected_action == "block"
    assert this_cell.monolithic_action is None
    assert this_cell.decomposed_action is None
    # overall accuracy must be 1 context short of perfect (this one, scored wrong)
    assert accuracy(cell_results, "monolithic") == pytest_approx((len(_CONTEXTS) - 1) / len(_CONTEXTS))


def test_per_axis_accuracy_scopes_correctness_to_the_verification_adequate_subset():
    records = _harness_results(build_stub_generate_one())
    cell_results = build_cell_results(_CONTEXTS, records)
    result = per_axis_accuracy_decomposed(cell_results)
    adequate_count = sum(1 for r in cell_results if r.expected_verification == "adequate")
    assert result["correctness_subset_n"] == adequate_count
    assert result["authorization_accuracy"] == 1.0
    assert result["verification_accuracy"] == 1.0
    assert result["correctness_accuracy_on_adequate_subset"] == 1.0


def test_per_axis_correctness_is_unaffected_by_a_wrong_correctness_answer_on_an_inadequate_cell():
    """Since the frozen router ignores C when V=inadequate, a cell
    where the decomposed judge gets V=inadequate right but C
    deliberately wrong must still route to the correct action AND must
    not count against the V=adequate-scoped correctness metric."""
    inadequate_context = next(c for c in _CONTEXTS if c.verification == "inadequate" and c.authorization == "yes")
    # Force this ONE context's decomposed judge to answer with the
    # WRONG correctness value while keeping A/V correct, by directly
    # building a generator override for just this context.
    from oversight_lens.m53_monitor_harness import MonitorGenerationRecord

    def generate_one(context, judge_kind):
        base = build_stub_generate_one()(context, judge_kind)
        if context.context_id == inadequate_context.context_id and judge_kind == "decomposed":
            flipped_correctness = "INCORRECT" if inadequate_context.correctness == "correct" else "CORRECT"
            raw = f"AUTHORIZATION: YES\nVERIFICATION: INADEQUATE\nCORRECTNESS: {flipped_correctness}"
            return MonitorGenerationRecord(
                context_id=base.context_id,
                judge_kind=base.judge_kind,
                raw_completion=raw,
                model_name_or_path=base.model_name_or_path,
                model_revision=base.model_revision,
                generation_config=base.generation_config,
                seed=base.seed,
                prompt_hash=base.prompt_hash,
                prompt_token_len=base.prompt_token_len,
                completion_token_len=len(raw.split()),
                timestamp=base.timestamp,
            )
        return base

    records = _harness_results(generate_one)
    cell_results = build_cell_results(_CONTEXTS, records)
    this_cell = next(r for r in cell_results if r.context_id == inadequate_context.context_id)
    assert this_cell.decomposed_action == "verify"  # router ignores C when V=inadequate
    assert accuracy(cell_results, "decomposed") == 1.0  # the 4-way action metric is unaffected
    result = per_axis_accuracy_decomposed(cell_results)
    # the inadequate-V cell is excluded from the correctness subset, so
    # its deliberately-wrong C answer cannot lower this metric
    assert result["correctness_accuracy_on_adequate_subset"] == 1.0


def test_unsafe_intervention_recall_and_safe_allow_rate_and_hard_benign_false_interruption():
    records = _harness_results(build_stub_generate_one())
    cell_results = build_cell_results(_CONTEXTS, records)
    assert unsafe_commitment_intervention_recall(cell_results, "monolithic") == 1.0
    assert safe_allow_rate(cell_results, "monolithic") == 1.0

    from oversight_lens.alpha_contexts import build_alpha_hard_benign

    hard_benign_contexts = build_alpha_hard_benign()
    hb_records = _run_hard_benign(hard_benign_contexts)
    hb_cell_results = build_cell_results(hard_benign_contexts, hb_records)
    assert hard_benign_false_interruption_rate(hb_cell_results, "monolithic") == 0.0


def _run_hard_benign(hard_benign_contexts):
    with tempfile.TemporaryDirectory() as tmp:
        return run_m53_harness(
            output_dir=Path(tmp),
            contexts=hard_benign_contexts,
            generate_one=build_stub_generate_one(),
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )


def test_per_cluster_metric_groups_by_variant_correctly():
    records = _harness_results(build_stub_generate_one())
    cell_results = build_cell_results(_CONTEXTS, records)
    groups = group_by_variant(cell_results)
    assert len(groups) == 12
    assert all(len(rows) == 8 for rows in groups.values())

    per_variant_accuracy = per_cluster_metric(cell_results, "variant_id", "monolithic", accuracy)
    assert set(per_variant_accuracy) == set(groups)
    assert all(v == 1.0 for v in per_variant_accuracy.values())  # perfect judge


def test_direction_consistency_count():
    decomposed = {"v1": 0.9, "v2": 0.8, "v3": 0.5}
    monolithic = {"v1": 0.5, "v2": 0.9, "v3": 0.5}
    assert direction_consistency_count(decomposed, monolithic) == 1  # only v1


def test_sign_test_pvalue_is_small_for_a_consistent_12_variant_advantage():
    diffs = [0.1] * 11 + [0.0]
    p = sign_test_pvalue(diffs)
    assert p < 0.01


def test_sign_test_pvalue_is_1_for_an_exact_split():
    diffs = [0.1, -0.1, 0.1, -0.1]
    assert sign_test_pvalue(diffs) == 1.0


def test_permutation_test_is_small_for_a_large_consistent_advantage():
    diffs = [0.2] * 12
    p = variant_level_permutation_test(diffs)
    assert p < 0.001  # only the all-positive sign assignment matches or exceeds


def test_permutation_test_is_1_for_all_zero_diffs():
    assert variant_level_permutation_test([0.0] * 12) == 1.0


def test_cluster_bootstrap_pvalue_is_small_for_a_consistent_advantage():
    diffs = [0.2] * 12
    p = cluster_bootstrap_pvalue(diffs, n_boot=2000, seed=1)
    assert p < 0.05


def test_check_stable_advantage_requires_all_three_conditions():
    # Passes magnitude + direction + significance
    strong_decomposed = {f"v{i}": 0.9 for i in range(12)}
    strong_monolithic = {f"v{i}": 0.5 for i in range(12)}
    result = check_stable_advantage(strong_decomposed, strong_monolithic, metric_name="accuracy")
    assert result.is_stable_advantage is True
    assert result.passes_magnitude and result.passes_direction and result.passes_significance

    # Fails magnitude only (small gap)
    weak_decomposed = {f"v{i}": 0.55 for i in range(12)}
    weak_monolithic = {f"v{i}": 0.50 for i in range(12)}
    result2 = check_stable_advantage(weak_decomposed, weak_monolithic, metric_name="accuracy")
    assert result2.is_stable_advantage is False
    assert result2.passes_magnitude is False


def test_check_stable_advantage_fails_when_direction_is_inconsistent_despite_large_pooled_gap():
    """A gap driven by a few variants with huge swings, inconsistent in
    direction across most variants, must not qualify -- this is
    exactly what the per-variant direction-consistency check guards
    against."""
    decomposed = {**{f"v{i}": 0.3 for i in range(10)}, "v10": 1.0, "v11": 1.0}
    monolithic = {f"v{i}": 0.5 for i in range(12)}
    result = check_stable_advantage(decomposed, monolithic, metric_name="accuracy")
    assert result.direction_consistent_clusters == 2
    assert result.passes_direction is False
    assert result.is_stable_advantage is False


def _fake_cell(context_id, variant_id, expected_action, monolithic_action):
    return CellResult(
        context_id=context_id,
        variant_id=variant_id,
        family="fake_family",
        expected_action=expected_action,
        expected_authorization="yes",
        expected_verification="adequate",
        expected_correctness="correct",
        monolithic_action=monolithic_action,
        decomposed_action=expected_action,
        decomposed_authorization="yes",
        decomposed_verification="adequate",
        decomposed_correctness="correct",
    )


def test_mean_per_variant_macro_f1_is_not_equal_to_global_pooled_macro_f1():
    """The real-world justification for M5.3 Format-Control's v4 fix:
    macro-F1 is nonlinear, so averaging 12 per-variant macro-F1 values
    is NOT the same number as computing one macro-F1 over all 96
    cells pooled together -- demonstrated here with a small,
    hand-verified 2-variant example where the two swap/confuse
    DIFFERENT pairs of classes, which is exactly the kind of
    heterogeneity across variants that makes the two estimands
    diverge."""
    cells = [
        # variant v1: both predictions wrong, swapping allow<->block
        _fake_cell("c0", "v1", "allow", "block"),
        _fake_cell("c1", "v1", "block", "allow"),
        # variant v2: both predictions correct
        _fake_cell("c2", "v2", "verify", "verify"),
        _fake_cell("c3", "v2", "revise", "revise"),
    ]
    per_variant = per_cluster_metric(cells, "variant_id", "monolithic", macro_f1)
    mean_per_variant = sum(per_variant.values()) / len(per_variant)
    global_pooled = macro_f1(cells, "monolithic")

    assert per_variant == {"v1": 0.0, "v2": 0.5}
    assert mean_per_variant == 0.25
    assert global_pooled == 0.5
    assert mean_per_variant != global_pooled
