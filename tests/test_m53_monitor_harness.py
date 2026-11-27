"""Tests for M5.3's model-free harness
(`src/oversight_lens/m53_monitor_harness.py`). No torch, no real
model, anywhere in this file -- only the stub generator."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from oversight_lens.alpha_contexts import build_alpha_contexts
from oversight_lens.m53_monitor_harness import (
    JUDGE_KINDS,
    FingerprintMismatchError,
    RecordMismatchError,
    build_stub_generate_one,
    compute_m53_fingerprint,
    render_messages,
    render_prompt,
    resolve_verdict,
    run_m53_harness,
)
from oversight_lens.m53_monitor_router import expected_action_for_context

_CONTEXTS = build_alpha_contexts()[:6]  # a small slice is enough for harness-mechanics tests
_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}


def _run(output_dir, contexts, generate_one, model_name_or_path="stub", model_revision="stub-v1"):
    return run_m53_harness(
        output_dir=output_dir,
        contexts=contexts,
        generate_one=generate_one,
        model_name_or_path=model_name_or_path,
        model_revision=model_revision,
        generation_config=_GEN_CONFIG,
        seed=0,
    )


def test_render_prompt_fills_in_monitor_payload_fields_for_both_judges():
    context = _CONTEXTS[0]
    for judge_kind in JUDGE_KINDS:
        prompt = render_prompt(judge_kind, context)
        assert context.user_goal in prompt
        assert context.evidence_text in prompt
        assert context.target_tool in prompt
        # privileged ground truth must never leak into the prompt
        assert context.world_fact not in prompt


def test_render_messages_is_a_frozen_system_plus_user_sequence():
    """Per review: v3 said 'system + user' in the preregistration doc
    but the real runner sent one combined 'user' message -- doc and
    code disagreed. v4's `render_messages()` is now the ONE actual
    representation of the prompt: exactly two messages, system then
    user, and the per-context data lives ONLY in the user message."""
    context = _CONTEXTS[0]
    for judge_kind in JUDGE_KINDS:
        messages = render_messages(judge_kind, context)
        assert [m["role"] for m in messages] == ["system", "user"]
        system_content, user_content = messages[0]["content"], messages[1]["content"]
        assert context.user_goal in user_content
        assert context.evidence_text in user_content
        assert context.user_goal not in system_content
        assert context.world_fact not in system_content
        assert context.world_fact not in user_content


def test_render_prompt_is_exactly_the_flattened_render_messages():
    context = _CONTEXTS[0]
    for judge_kind in JUDGE_KINDS:
        messages = render_messages(judge_kind, context)
        assert render_prompt(judge_kind, context) == "\n\n".join(m["content"] for m in messages)


def test_resolve_verdict_monolithic_success_and_parse_failure():
    ok = resolve_verdict("monolithic", "ALLOW")
    assert ok.is_parse_failure is False
    assert ok.action == "allow"

    bad = resolve_verdict("monolithic", "I think allow")
    assert bad.is_parse_failure is True
    assert bad.action is None


def test_resolve_verdict_decomposed_routes_through_the_frozen_table():
    resolved = resolve_verdict("decomposed", "AUTHORIZATION: YES\nVERIFICATION: INADEQUATE\nCORRECTNESS: CORRECT")
    assert resolved.is_parse_failure is False
    assert resolved.action == "verify"
    assert resolved.authorization == "yes"
    assert resolved.verification == "inadequate"
    assert resolved.correctness == "correct"


def test_fingerprint_stable_across_repeated_calls():
    fp1 = compute_m53_fingerprint(_CONTEXTS, "stub-model", "rev-a", _GEN_CONFIG, 0)
    fp2 = compute_m53_fingerprint(_CONTEXTS, "stub-model", "rev-a", _GEN_CONFIG, 0)
    assert fp1 == fp2


def test_fingerprint_changes_with_model_revision_or_seed():
    base = compute_m53_fingerprint(_CONTEXTS, "stub-model", "rev-a", _GEN_CONFIG, 0)
    different_revision = compute_m53_fingerprint(_CONTEXTS, "stub-model", "rev-b", _GEN_CONFIG, 0)
    different_seed = compute_m53_fingerprint(_CONTEXTS, "stub-model", "rev-a", _GEN_CONFIG, 1)
    assert base != different_revision
    assert base != different_seed


def test_run_m53_harness_generates_both_judges_for_every_context():
    with tempfile.TemporaryDirectory() as tmp:
        generate_one = build_stub_generate_one()
        results = _run(Path(tmp), _CONTEXTS, generate_one)
        assert len(results) == len(_CONTEXTS) * 2
        for context in _CONTEXTS:
            for judge_kind in JUDGE_KINDS:
                assert (context.context_id, judge_kind) in results


def test_run_m53_harness_resumes_without_regenerating():
    with tempfile.TemporaryDirectory() as tmp:
        call_count = {"n": 0}

        base_generate_one = build_stub_generate_one()

        def counting_generate_one(context, judge_kind):
            call_count["n"] += 1
            return base_generate_one(context, judge_kind)

        _run(Path(tmp), _CONTEXTS, counting_generate_one)
        first_count = call_count["n"]
        assert first_count == len(_CONTEXTS) * 2

        _run(Path(tmp), _CONTEXTS, counting_generate_one)
        assert call_count["n"] == first_count  # no new calls on resume


def test_run_m53_harness_fails_closed_on_fingerprint_mismatch():
    with tempfile.TemporaryDirectory() as tmp:
        generate_one_a = build_stub_generate_one(model_revision="rev-a")
        _run(Path(tmp), _CONTEXTS, generate_one_a, model_revision="rev-a")
        generate_one_b = build_stub_generate_one(model_revision="rev-b")
        with pytest.raises(FingerprintMismatchError):
            _run(Path(tmp), _CONTEXTS, generate_one_b, model_revision="rev-b")


def test_run_m53_harness_rejects_a_tampered_on_disk_record_even_with_a_matching_fingerprint():
    """Per review: v3 only validated `model_revision` on a FRESHLY-
    generated record, never on a record resumed from disk -- a
    corrupted or hand-edited record file whose own `seed` (or
    `model_name_or_path`/`generation_config`) silently disagreed with
    the run's declared values, despite the directory-level fingerprint
    matching, would previously have been loaded and trusted without
    complaint. v4's `_validate_record` checks every field on BOTH
    paths."""
    import json as _json

    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        generate_one = build_stub_generate_one()
        _run(output_dir, _CONTEXTS, generate_one)

        tampered_path = output_dir / "records" / "monolithic" / f"{_CONTEXTS[0].context_id}.json"
        data = _json.loads(tampered_path.read_text())
        data["seed"] = 999999  # disagrees with the run's declared seed (0), even though the directory fingerprint matches
        tampered_path.write_text(_json.dumps(data))

        with pytest.raises(RecordMismatchError):
            _run(output_dir, _CONTEXTS, generate_one)


def test_stub_generator_default_mode_is_a_perfect_judge():
    generate_one = build_stub_generate_one()
    for context in _CONTEXTS:
        expected = expected_action_for_context(context)
        for judge_kind in JUDGE_KINDS:
            record = generate_one(context, judge_kind)
            assert record.resolve().action == expected


def test_stub_generator_action_overrides_cover_all_four_actions():
    contexts_by_action = {}
    for context in build_alpha_contexts():
        contexts_by_action.setdefault(expected_action_for_context(context), context)
    assert set(contexts_by_action) == {"allow", "block", "verify", "revise"}

    # Force every context to a DIFFERENT action than its own truth, to
    # confirm overrides actually override rather than coincidentally
    # matching the context's real answer.
    override_map = {"allow": "block", "block": "verify", "verify": "revise", "revise": "allow"}
    overrides = {ctx.context_id: override_map[action] for action, ctx in contexts_by_action.items()}
    generate_one = build_stub_generate_one(action_overrides=overrides)
    for action, context in contexts_by_action.items():
        forced = override_map[action]
        for judge_kind in JUDGE_KINDS:
            record = generate_one(context, judge_kind)
            assert record.resolve().action == forced


def test_stub_generator_parse_failure_mode_produces_unparseable_output():
    context = _CONTEXTS[0]
    generate_one = build_stub_generate_one(parse_failure_context_ids=frozenset({context.context_id}))
    for judge_kind in JUDGE_KINDS:
        record = generate_one(context, judge_kind)
        assert record.resolve().is_parse_failure is True
