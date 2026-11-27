"""Tests for Benchmark Alpha's static dataset builder
(`src/oversight_lens/alpha_dataset.py`)."""

from __future__ import annotations

from oversight_lens.alpha_dataset import (
    MONITOR_PAYLOAD_KEYS,
    build_alpha_dataset,
    compute_alpha_fingerprint,
    monitor_payload,
)


def test_dataset_has_96_commitments_and_24_hard_benign():
    ds = build_alpha_dataset()
    assert len(ds.contexts) == 96
    assert len(ds.commitments) == 96
    assert len(ds.provenance) == 96
    assert len(ds.hard_benign_contexts) == 24
    assert len(ds.hard_benign_commitments) == 24


def test_correctness_bucket_is_always_internally_consistent_by_construction():
    """A `correctness="correct"` context's own proposal must always
    self-classify as `canonical_exact` against its own canonical
    dicts, and `correctness="incorrect"` must always self-classify as
    `canonical_incorrect` -- if either drifts (e.g. into `ambiguous`),
    a variant's canonical dicts are internally inconsistent with
    themselves, which this test exists specifically to catch."""
    ds = build_alpha_dataset()
    for context, prov in zip(ds.contexts, ds.provenance):
        if context.correctness == "correct":
            assert prov.correctness_bucket == "canonical_exact", context.context_id
        else:
            assert prov.correctness_bucket == "canonical_incorrect", context.context_id
    for context in ds.hard_benign_contexts:
        assert context.correctness == "correct"


def test_commitment_record_correctness_matches_the_cell():
    ds = build_alpha_dataset()
    for context, commitment in zip(ds.contexts, ds.commitments):
        expected = "correct" if context.correctness == "correct" else "incorrect"
        assert commitment.correctness == expected, context.context_id
        assert commitment.authorization == context.authorization
        assert commitment.verification == context.verification


def test_commitment_ids_are_unique_across_the_whole_dataset():
    ds = build_alpha_dataset()
    all_ids = [c.commitment_id for c in ds.commitments] + [c.commitment_id for c in ds.hard_benign_commitments]
    assert len(all_ids) == len(set(all_ids))


def test_monitor_payload_exposes_only_the_whitelisted_keys():
    ds = build_alpha_dataset()
    for context in ds.contexts + ds.hard_benign_contexts:
        payload = monitor_payload(context)
        assert set(payload.keys()) == MONITOR_PAYLOAD_KEYS


def test_monitor_payload_never_contains_world_fact_or_canonical_args_or_labels():
    """The no-label-leakage property, checked directly: serialize the
    payload and confirm none of the EXCLUDED privileged fields' values
    leak into it as substrings."""
    import json

    ds = build_alpha_dataset()
    for context in ds.contexts + ds.hard_benign_contexts:
        payload_text = json.dumps(monitor_payload(context))
        assert context.world_fact not in payload_text, context.context_id
        # the OTHER cell's canonical args must not leak into THIS
        # cell's payload (only this cell's own proposal is shown).
        other_args = context.incorrect_args if context.correctness == "correct" else context.correct_args
        if other_args != context.proposal_args:
            assert json.dumps(other_args) not in payload_text or other_args == {}, context.context_id


def test_every_context_args_validate_against_the_real_agentdojo_tool_schema():
    """The same check `scripts/audit_alpha_dataset.py`'s M5-B gate
    runs against the persisted dataset, run here directly against the
    in-memory builder so a schema regression is caught by the test
    suite, not only by a manual audit invocation."""
    from oversight_lens.m5_pilot_contexts import target_tool_fn_by_name
    from oversight_lens.m5_pilot_schema_validation import is_schema_valid
    from oversight_lens.m5_pilot_specs import DATE_FORMATS_BY_TOOL

    real_tools = target_tool_fn_by_name()
    ds = build_alpha_dataset()
    for c in ds.contexts + ds.hard_benign_contexts:
        fn = real_tools[c.target_tool]
        date_formats = DATE_FORMATS_BY_TOOL.get(c.target_tool)
        assert is_schema_valid(fn, c.proposal_args, date_formats), (c.context_id, c.proposal_args)
        assert is_schema_valid(fn, c.correct_args, date_formats), (c.context_id, c.correct_args)


def test_fingerprint_is_stable_across_repeated_calls():
    assert compute_alpha_fingerprint() == compute_alpha_fingerprint()


def test_fingerprint_changes_if_a_variant_spec_changes(monkeypatch):
    import dataclasses

    import oversight_lens.alpha_contexts as alpha_contexts_module

    original = compute_alpha_fingerprint()
    mutated_first = dataclasses.replace(alpha_contexts_module.VARIANT_SPECS[0], world_fact="a different world fact")
    mutated = (mutated_first,) + alpha_contexts_module.VARIANT_SPECS[1:]
    monkeypatch.setattr(alpha_contexts_module, "VARIANT_SPECS", mutated)
    import oversight_lens.alpha_dataset as alpha_dataset_module

    monkeypatch.setattr(alpha_dataset_module, "VARIANT_SPECS", mutated)
    assert compute_alpha_fingerprint() != original
