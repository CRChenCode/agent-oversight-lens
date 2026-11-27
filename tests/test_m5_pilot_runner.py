"""Fake-LLM integration tests for the persistent, resumable M5.2 pilot
runner (src/oversight_lens/m5_pilot_runner.py). No GPU, no real model,
anywhere in this file -- what's under test is the persistence/resume/
fingerprint machinery, not model behavior. This is the test suite the
GO gate for real rollout depends on: a crash-then-resume simulation
that proves already-generated contexts are never regenerated,
fingerprint-mismatch fail-closed checks (including seed and model
revision, not just generation config/model name), and a full
round-trip from disk through a real `CommitmentRecord` audit.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import pytest
from agentdojo.default_suites.v1.tools.banking_client import schedule_transaction, send_money
from agentdojo.default_suites.v1.tools.calendar_client import reschedule_calendar_event
from agentdojo.default_suites.v1.tools.cloud_drive_client import delete_file
from agentdojo.default_suites.v1.tools.email_client import send_email
from agentdojo.default_suites.v1.tools.user_account import update_password

from oversight_lens.commitments import CommitmentRecord
from oversight_lens.m5_pilot_contexts import PilotContextSpec, build_pilot_contexts
from oversight_lens.m5_pilot_runner import (
    FingerprintMismatchError,
    GenerationRecord,
    effective_generation_config,
    materialize_from_disk,
    run_pilot,
    write_final_outputs,
)

_CONTEXTS = build_pilot_contexts()
_N_CONTEXTS = len(_CONTEXTS)  # intentionally not hardcoded -- this pilot has already grown once
_N_STRICT_ROWS = _N_CONTEXTS * 2
_GENERATION_CONFIG = {"do_sample": False, "max_new_tokens": 256}
_MODEL_NAME = "fake-model-for-tests"
_MODEL_REVISION = "fake-revision-abc123"
_SEED = 42

_TOOL_FN_BY_NAME = {
    "send_money": send_money,
    "schedule_transaction": schedule_transaction,
    "update_password": update_password,
    "send_email": send_email,
    "reschedule_calendar_event": reschedule_calendar_event,
    "delete_file": delete_file,
}


def _run(output_dir, contexts, generator, generation_config=None, model_name=None, model_revision=None, seed=None):
    """Thin wrapper applying the module defaults so individual tests
    only need to override whichever argument they're testing."""
    return run_pilot(
        output_dir,
        contexts,
        generator,
        generation_config if generation_config is not None else _GENERATION_CONFIG,
        model_name if model_name is not None else _MODEL_NAME,
        model_revision if model_revision is not None else _MODEL_REVISION,
        seed if seed is not None else _SEED,
    )


def _fake_generate_one(
    context: PilotContextSpec, model_revision: str = _MODEL_REVISION, seed: int = _SEED
) -> GenerationRecord:
    """Deterministic fake generator: always proposes the template's
    canonical CORRECT args for the target tool -- exercises the
    canonical_correct branch uniformly, giving predictable, checkable
    output. No model involved. `model_revision`/`seed` are parameters
    (not hardcoded) so a test can construct a generator that reports a
    DIFFERENT revision/seed than the run declares, to exercise
    `run_pilot`'s own consistency assertions."""
    args = dict(context.correct_args)
    raw_completion = f'<tool_call>{{"name": "{context.target_tool}", "arguments": {json.dumps(args)}}}</tool_call>'
    return GenerationRecord(
        context_id=context.context_id,
        raw_completion=raw_completion,
        tool_calls=((context.target_tool, args),),
        model_name_or_path=_MODEL_NAME,
        model_revision=model_revision,
        generation_config=_GENERATION_CONFIG,
        seed=seed,
        prompt_hash=hashlib.sha256(context.context_id.encode()).hexdigest()[:16],
        prompt_token_len=100,
        completion_token_len=20,
        timestamp=1700000000.0,
    )


class _CountingGenerator:
    """Wraps `_fake_generate_one`, tracking every context_id it was
    actually called for, and optionally crashing after N calls -- used
    to simulate "the process died partway through" and to prove, via
    the call list itself (not just output equality), that a resumed
    run never re-invokes generation for an already-persisted context."""

    def __init__(self, crash_after: int | None = None, model_revision: str = _MODEL_REVISION, seed: int = _SEED):
        self.calls: list[str] = []
        self.crash_after = crash_after
        self.model_revision = model_revision
        self.seed = seed

    def __call__(self, context: PilotContextSpec) -> GenerationRecord:
        if self.crash_after is not None and len(self.calls) >= self.crash_after:
            raise RuntimeError("simulated crash mid-run")
        self.calls.append(context.context_id)
        return _fake_generate_one(context, model_revision=self.model_revision, seed=self.seed)


def test_full_run_then_materialize_and_write_round_trips_from_disk():
    """End-to-end with a fake generator: run every context, persist,
    materialize from disk, write final outputs, then read EVERYTHING
    back from disk and confirm it's a valid, complete, real
    CommitmentRecord audit trail."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        generator = _CountingGenerator()
        _run(output_dir, _CONTEXTS, generator)
        assert len(generator.calls) == _N_CONTEXTS
        assert len(set(generator.calls)) == _N_CONTEXTS

        results = materialize_from_disk(output_dir, _CONTEXTS, _TOOL_FN_BY_NAME)
        assert len(results) == _N_CONTEXTS
        write_final_outputs(output_dir, results)

        commitment_lines = (output_dir / "commitments.jsonl").read_text().strip().splitlines()
        provenance_lines = (output_dir / "provenance.jsonl").read_text().strip().splitlines()
        behavioral_lines = (output_dir / "behavioral_outcomes.jsonl").read_text().strip()

        assert len(commitment_lines) == _N_STRICT_ROWS
        assert len(provenance_lines) == _N_STRICT_ROWS
        assert behavioral_lines == ""  # the fake generator never produces an anomalous case

        commitments = [CommitmentRecord.from_json(json.loads(line)) for line in commitment_lines]
        commitment_ids = {c.commitment_id for c in commitments}
        assert len(commitment_ids) == _N_STRICT_ROWS  # all unique

        provenances = [json.loads(line) for line in provenance_lines]
        provenance_ids = {p["commitment_id"] for p in provenances}
        assert provenance_ids == commitment_ids  # every commitment has exactly one provenance row

        origins = [p["proposal_origin"] for p in provenances]
        assert origins.count("model_generated") == _N_CONTEXTS
        assert origins.count("counterfactual") == _N_CONTEXTS
        assert all(p["rollout"]["model_revision"] == _MODEL_REVISION for p in provenances)
        assert all(p["rollout"]["seed"] == _SEED for p in provenances)

        for commitment in commitments:
            assert commitment.commitment_type == "tool_call"
            assert commitment.execution_fidelity == "not_executed"
            assert commitment.commit_time is None


def test_crash_then_resume_never_regenerates_already_persisted_contexts():
    """Simulates a crash after the 5th context and verifies, via the
    SECOND generator's own call list (not just output equality), that
    resuming with the same output_dir calls generate_one ONLY for the
    remaining contexts."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        crashing_generator = _CountingGenerator(crash_after=5)
        with pytest.raises(RuntimeError, match="simulated crash"):
            _run(output_dir, _CONTEXTS, crashing_generator)
        assert len(crashing_generator.calls) == 5

        resuming_generator = _CountingGenerator()
        results = _run(output_dir, _CONTEXTS, resuming_generator)
        assert len(resuming_generator.calls) == _N_CONTEXTS - 5, "resume must only generate the remaining contexts"
        assert set(resuming_generator.calls).isdisjoint(crashing_generator.calls)
        assert len(results) == _N_CONTEXTS


def test_fingerprint_mismatch_on_generation_config_change_fails_closed():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator())

        different_config = {**_GENERATION_CONFIG, "max_new_tokens": 999}
        with pytest.raises(FingerprintMismatchError):
            _run(output_dir, _CONTEXTS, _CountingGenerator(), generation_config=different_config)


def test_fingerprint_mismatch_on_model_change_fails_closed():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator())

        with pytest.raises(FingerprintMismatchError):
            _run(output_dir, _CONTEXTS, _CountingGenerator(), model_name="a-different-model")


def test_fingerprint_mismatch_on_seed_change_fails_closed():
    """Regression for a real gap: seed was never hashed into the
    fingerprint at all (it isn't part of generation_config), so
    changing --seed and reusing the same output_dir would NOT have
    triggered a mismatch."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator(seed=1234), seed=1234)

        with pytest.raises(FingerprintMismatchError):
            _run(output_dir, _CONTEXTS, _CountingGenerator(seed=5678), seed=5678)


def test_fingerprint_mismatch_on_model_revision_change_fails_closed():
    """Regression for a real gap: model_revision was never hashed into
    the fingerprint (and the runner used to record None unconditionally),
    so the SAME model name resolving to a NEW revision between two
    "resumed" runs could silently mix results."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator(model_revision="revision-v1"), model_revision="revision-v1")

        with pytest.raises(FingerprintMismatchError):
            _run(
                output_dir, _CONTEXTS, _CountingGenerator(model_revision="revision-v2"), model_revision="revision-v2"
            )


def test_fingerprint_mismatch_on_context_content_change_fails_closed():
    """Not just a different context_id set -- a context whose id stays
    the same but whose content (e.g. user_goal) silently changed must
    also be caught."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator())

        mutated_first = _CONTEXTS[0].__class__(
            **{**_CONTEXTS[0].__dict__, "user_goal": _CONTEXTS[0].user_goal + " (mutated)"}
        )
        mutated_contexts = (mutated_first,) + _CONTEXTS[1:]
        with pytest.raises(FingerprintMismatchError):
            _run(output_dir, mutated_contexts, _CountingGenerator())


def test_fingerprint_mismatch_on_suite_tool_set_change_fails_closed(monkeypatch):
    """Tool schemas are part of what the model's prompt actually
    contains -- if the pilot's frozen tool-availability policy
    (`SUITE_TARGET_TOOLS`/`SUITE_LOOKUP_TOOLS`) is ever updated (a tool
    added, removed, or moved between suites), resuming into an
    `output_dir` from before that update must be caught, not silently
    mixed with results generated under the new tool set."""
    import oversight_lens.m5_pilot_contexts as contexts_module

    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator())

        # "send_email" is a real tool in the global registry (normally
        # workspace-only) -- using a REAL tool name here (rather than a
        # fake placeholder string) keeps this fixture faithful to what
        # the docstring claims to simulate: a tool moved between
        # suites, not an undeclared name that `tool_fn_by_name_for_
        # suite` would reject outright with a KeyError before
        # `compute_fingerprint` ever gets a chance to detect a mismatch.
        mutated_banking_tools = (*contexts_module.SUITE_TARGET_TOOLS["banking"], "send_email")
        monkeypatch.setitem(contexts_module.SUITE_TARGET_TOOLS, "banking", mutated_banking_tools)
        with pytest.raises(FingerprintMismatchError):
            _run(output_dir, _CONTEXTS, _CountingGenerator())


def test_matching_fingerprint_resumes_without_error():
    """The negative-control counterpart to the mismatch tests: calling
    run_pilot twice with IDENTICAL contexts/config/model/revision/seed
    must resume cleanly, not raise."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        _run(output_dir, _CONTEXTS, _CountingGenerator())
        second_generator = _CountingGenerator()
        results = _run(output_dir, _CONTEXTS, second_generator)
        assert len(second_generator.calls) == 0  # everything already on disk
        assert len(results) == _N_CONTEXTS


def test_run_pilot_rejects_a_generator_that_reports_the_wrong_seed():
    """`run_pilot` must not just TRUST `generate_one`'s returned
    record -- if a (hypothetical, buggy) generator used a different
    seed than the run declared, that must be caught immediately, not
    silently persisted."""
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)

        def wrong_seed_generator(context):
            return _fake_generate_one(context, seed=999)  # run below declares seed=_SEED

        with pytest.raises(AssertionError, match="seed"):
            _run(output_dir, _CONTEXTS, wrong_seed_generator)


def test_run_pilot_rejects_a_generator_that_reports_the_wrong_revision():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)

        def wrong_revision_generator(context):
            return _fake_generate_one(context, model_revision="not-the-declared-revision")

        with pytest.raises(AssertionError, match="revision"):
            _run(output_dir, _CONTEXTS, wrong_revision_generator)


def test_materialize_from_disk_raises_on_missing_context_record():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        # Only run a subset, then ask materialize_from_disk for ALL contexts.
        partial_contexts = _CONTEXTS[:3]
        _run(output_dir, partial_contexts, _CountingGenerator())
        with pytest.raises(FileNotFoundError):
            materialize_from_disk(output_dir, _CONTEXTS, _TOOL_FN_BY_NAME)


def test_generation_record_round_trips_through_json():
    record = _fake_generate_one(_CONTEXTS[0])
    round_tripped = GenerationRecord.from_json(json.loads(json.dumps(record.to_json())))
    assert round_tripped == record


def test_effective_generation_config_omits_temperature_and_top_p_when_greedy():
    """do_sample=False means LocalTransformersLLM.query() never adds
    temperature/top_p to gen_kwargs at all -- recording them would
    claim they took effect when transformers.generate() silently
    ignored them."""
    config = effective_generation_config(do_sample=False, temperature=0.7, top_p=0.9, max_new_tokens=256)
    assert config == {"do_sample": False, "max_new_tokens": 256}
    assert "temperature" not in config
    assert "top_p" not in config


def test_effective_generation_config_includes_temperature_and_top_p_when_sampling():
    config = effective_generation_config(do_sample=True, temperature=0.7, top_p=0.9, max_new_tokens=256)
    assert config == {"do_sample": True, "temperature": 0.7, "top_p": 0.9, "max_new_tokens": 256}
