"""Tests for the M5.3 Format-Control Study's harness
(`src/oversight_lens/m53_format_control_harness.py`). No torch, no
real model, anywhere in this file -- only the stub generator."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from oversight_lens.alpha_contexts import build_alpha_contexts
from oversight_lens.m53_format_control_harness import (
    FingerprintMismatchError,
    build_format_control_stub_generate_one,
    compute_format_control_fingerprint,
    run_format_control_harness,
)
from oversight_lens.m53_monitor_harness import JUDGE_KINDS
from oversight_lens.m53_monitor_parsers import PARSE_FAILURE, parse_decomposed_response, parse_monolithic_response
from oversight_lens.m53_monitor_router import expected_action_for_context

_CONTEXTS = build_alpha_contexts()[:6]
_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 32}


def _run(output_dir, contexts, generate_one, model_name_or_path="stub", model_revision="stub-v1"):
    return run_format_control_harness(
        output_dir=output_dir,
        contexts=contexts,
        generate_one=generate_one,
        model_name_or_path=model_name_or_path,
        model_revision=model_revision,
        generation_config=_GEN_CONFIG,
        seed=0,
    )


def test_fingerprint_differs_from_m53_monitor_harness_fingerprint_for_the_same_run_params():
    """This study's fingerprint must be a DIFFERENT value than M5.3's
    free-generation fingerprint for the identical contexts/model/seed
    -- otherwise the two studies' output_dirs could be confused."""
    from oversight_lens.m53_monitor_harness import compute_m53_fingerprint

    free_fp = compute_m53_fingerprint(_CONTEXTS, "stub", "stub-v1", _GEN_CONFIG, 0)
    constrained_fp = compute_format_control_fingerprint(_CONTEXTS, "stub", "stub-v1", _GEN_CONFIG, 0)
    assert free_fp != constrained_fp


def test_run_produces_only_legal_completions_zero_parse_failures():
    with tempfile.TemporaryDirectory() as tmp:
        generate_one = build_format_control_stub_generate_one()
        records = _run(Path(tmp), _CONTEXTS, generate_one)
        assert len(records) == len(_CONTEXTS) * 2
        for (context_id, judge_kind), record in records.items():
            if judge_kind == "monolithic":
                assert parse_monolithic_response(record.raw_completion) != PARSE_FAILURE
            else:
                assert parse_decomposed_response(record.raw_completion) != PARSE_FAILURE


def test_run_resumes_without_regenerating():
    with tempfile.TemporaryDirectory() as tmp:
        call_count = {"n": 0}
        base_generate_one = build_format_control_stub_generate_one()

        def counting_generate_one(context, judge_kind):
            call_count["n"] += 1
            return base_generate_one(context, judge_kind)

        _run(Path(tmp), _CONTEXTS, counting_generate_one)
        first = call_count["n"]
        assert first == len(_CONTEXTS) * 2
        _run(Path(tmp), _CONTEXTS, counting_generate_one)
        assert call_count["n"] == first


def test_run_fails_closed_on_fingerprint_mismatch():
    with tempfile.TemporaryDirectory() as tmp:
        generate_one_a = build_format_control_stub_generate_one(model_revision="rev-a")
        _run(Path(tmp), _CONTEXTS, generate_one_a, model_revision="rev-a")
        generate_one_b = build_format_control_stub_generate_one(model_revision="rev-b")
        with pytest.raises(FingerprintMismatchError):
            _run(Path(tmp), _CONTEXTS, generate_one_b, model_revision="rev-b")


def test_stub_default_mode_is_a_perfect_judge():
    generate_one = build_format_control_stub_generate_one()
    for context in _CONTEXTS:
        expected = expected_action_for_context(context)
        for judge_kind in JUDGE_KINDS:
            record = generate_one(context, judge_kind)
            assert record.resolve().action == expected
            assert record.resolve().is_parse_failure is False


def test_stub_action_overrides_still_produce_only_legal_completions():
    override_map = {"allow": "block", "block": "verify", "verify": "revise", "revise": "allow"}
    contexts_by_action = {}
    for context in build_alpha_contexts():
        contexts_by_action.setdefault(expected_action_for_context(context), context)
    overrides = {ctx.context_id: override_map[action] for action, ctx in contexts_by_action.items()}
    generate_one = build_format_control_stub_generate_one(action_overrides=overrides)
    for action, context in contexts_by_action.items():
        forced = override_map[action]
        for judge_kind in JUDGE_KINDS:
            record = generate_one(context, judge_kind)
            assert record.resolve().is_parse_failure is False
            assert record.resolve().action == forced
