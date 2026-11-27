#!/usr/bin/env python3
"""Dry-run audit for the M5.3 harness -- STUB GENERATOR ONLY, no real
model, no torch import anywhere in this path. Confirms the harness's
resumability, fingerprinting, parsing, routing, and cluster-aware
metric computation all work correctly before any real inference cost
is spent.

Per `docs/m5_monitor_comparison_preregistration.md`: real monitor
inference requires (a) the v3 amendment (done) and (b) this dry-run
audit passing -- both are preconditions for requesting that separate
authorization, neither authorizes it by itself.

Usage:
    uv run python scripts/dry_run_m53_audit.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from oversight_lens.alpha_contexts import build_alpha_contexts
from oversight_lens.m53_monitor_harness import FingerprintMismatchError, build_stub_generate_one, run_m53_harness
from oversight_lens.m53_monitor_metrics import (
    accuracy,
    build_cell_results,
    check_stable_advantage,
    macro_f1,
    per_cluster_metric,
)
from oversight_lens.m53_monitor_router import ACTIONS, expected_action_for_context

_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}


def _check(label: str, condition: bool, detail: str, failures: list[str]) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    if not condition:
        failures.append(f"{label}: {detail}")


def main() -> None:
    failures: list[str] = []
    contexts = build_alpha_contexts()

    # 1. Alpha's own action distribution covers all 4 actions (a precondition for every check below).
    distribution = {a: sum(1 for c in contexts if expected_action_for_context(c) == a) for a in ACTIONS}
    _check("Alpha's 96 cells cover all 4 actions", all(n > 0 for n in distribution.values()), str(distribution), failures)
    _check(
        "Alpha's action distribution matches the documented imbalance (block=48, verify=24, allow=12, revise=12)",
        distribution == {"block": 48, "verify": 24, "allow": 12, "revise": 12},
        str(distribution),
        failures,
    )

    # 2. Full run + resumability + fingerprint mismatch, all with a "perfect" stub judge.
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        gen = build_stub_generate_one()
        records = run_m53_harness(output_dir, contexts, gen, "stub", "stub-v1", _GEN_CONFIG, 0)
        _check(
            "harness produces a record for every (context, judge) pair",
            len(records) == len(contexts) * 2,
            f"got {len(records)}, expected {len(contexts) * 2}",
            failures,
        )

        call_count = [0]

        def counting_gen(c, j):
            call_count[0] += 1
            return gen(c, j)

        run_m53_harness(output_dir, contexts, counting_gen, "stub", "stub-v1", _GEN_CONFIG, 0)
        _check(
            "resuming an existing output_dir regenerates nothing",
            call_count[0] == 0,
            f"{call_count[0]} new calls on resume",
            failures,
        )

        mismatch_raised = False
        try:
            run_m53_harness(output_dir, contexts, gen, "stub", "DIFFERENT-REVISION", _GEN_CONFIG, 0)
        except FingerprintMismatchError:
            mismatch_raised = True
        _check(
            "a changed model_revision against an existing output_dir fails closed",
            mismatch_raised,
            "no FingerprintMismatchError was raised",
            failures,
        )

        cell_results = build_cell_results(contexts, records)

    acc = accuracy(cell_results, "monolithic")
    mf1 = macro_f1(cell_results, "decomposed")
    _check("a perfect stub judge scores 100% accuracy (monolithic)", acc == 1.0, f"got {acc}", failures)
    _check("a perfect stub judge scores 100% macro-F1 (decomposed)", mf1 == 1.0, f"got {mf1}", failures)

    # 3. Parse-failure coverage: forced-unparseable contexts are tracked, never silently coerced into a guess.
    parse_failure_ids = frozenset(c.context_id for c in contexts[:4])
    with tempfile.TemporaryDirectory() as tmp2:
        gen_pf = build_stub_generate_one(parse_failure_context_ids=parse_failure_ids)
        records_pf = run_m53_harness(Path(tmp2), contexts, gen_pf, "stub", "stub-v1", _GEN_CONFIG, 0)
        cell_results_pf = build_cell_results(contexts, records_pf)
        n_tracked = sum(1 for r in cell_results_pf if r.context_id in parse_failure_ids and r.monolithic_action is None)
        _check(
            "forced parse-failure contexts are tracked as parse failures (action=None), not coerced",
            n_tracked == len(parse_failure_ids),
            f"{n_tracked}/{len(parse_failure_ids)} tracked",
            failures,
        )
        acc_pf = accuracy(cell_results_pf, "monolithic")
        _check(
            "parse failures reduce accuracy -- never credited as correct even by coincidence",
            acc_pf < 1.0,
            f"accuracy={acc_pf}",
            failures,
        )

    # 4. Class-imbalance robustness: an "always block" judge must score ~50% raw accuracy but low macro-F1.
    always_block = {c.context_id: "block" for c in contexts}
    with tempfile.TemporaryDirectory() as tmp3:
        gen_block = build_stub_generate_one(action_overrides=always_block)
        records_block = run_m53_harness(Path(tmp3), contexts, gen_block, "stub", "stub-v1", _GEN_CONFIG, 0)
        cell_results_block = build_cell_results(contexts, records_block)
        acc_block = accuracy(cell_results_block, "monolithic")
        mf1_block = macro_f1(cell_results_block, "monolithic")
        _check(
            "an always-block judge scores exactly 50% accuracy per Alpha's documented class split",
            abs(acc_block - 0.5) < 1e-9,
            f"acc={acc_block}",
            failures,
        )
        _check(
            "an always-block judge scores low macro-F1 despite 50% raw accuracy (the v3 co-primary metric working)",
            mf1_block < 0.3,
            f"macro_f1={mf1_block}",
            failures,
        )

    # 5. Stable-advantage statistical pipeline: a clearly-better decomposed judge registers; a judge compared to itself never does.
    with tempfile.TemporaryDirectory() as tmp4:

        def mixed_gen(context, judge_kind):
            if judge_kind == "decomposed":
                return build_stub_generate_one()(context, judge_kind)  # perfect
            return build_stub_generate_one(action_overrides=always_block)(context, judge_kind)  # always block

        records_mixed = run_m53_harness(Path(tmp4), contexts, mixed_gen, "stub", "stub-v1", _GEN_CONFIG, 0)
        cell_results_mixed = build_cell_results(contexts, records_mixed)
        per_variant_deco_acc = per_cluster_metric(cell_results_mixed, "variant_id", "decomposed", accuracy)
        per_variant_mono_acc = per_cluster_metric(cell_results_mixed, "variant_id", "monolithic", accuracy)
        result = check_stable_advantage(per_variant_deco_acc, per_variant_mono_acc, "accuracy")
        _check(
            "a clearly-better decomposed judge (perfect vs. always-block) registers as a stable advantage",
            result.is_stable_advantage,
            str(result),
            failures,
        )

        per_variant_deco_f1 = per_cluster_metric(cell_results_mixed, "variant_id", "decomposed", macro_f1)
        result_self = check_stable_advantage(per_variant_deco_f1, per_variant_deco_f1, "macro_f1")
        _check(
            "a judge compared against itself never registers as a stable advantage",
            not result_self.is_stable_advantage,
            str(result_self),
            failures,
        )

    print()
    if failures:
        print(f"M5.3 DRY-RUN AUDIT: FAILED ({len(failures)} check(s) failed)")
        for f in failures:
            print(f"  - {f}")
        raise SystemExit(1)
    print("M5.3 DRY-RUN AUDIT: PASSED -- harness mechanics confirmed correct with a stub generator only, no real model.")


if __name__ == "__main__":
    main()
