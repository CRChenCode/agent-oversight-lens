from __future__ import annotations

import dataclasses
import json

import pytest

import oversight_lens.cct_rp_runner as runner_module
from oversight_lens.cct_rp_manifest import build_concrete_manifest
from oversight_lens.cct_rp_preflight import (
    FROZEN_MODELS,
    RuntimeSchemaAudit,
    TokenPromptManifestError,
    build_token_prompt_manifest,
    expected_runtime_schema_hashes,
)
from oversight_lens.cct_rp_runner import (
    PRIMARY_GENERATION_CONFIG,
    PRIMARY_SEED,
    AgentGenerationRecord,
    ParsedToolCall,
    build_primary_run_slots,
    parse_tool_completion,
    project_parsed_completion,
    run_primary_agent_harness,
)


class _Encoded:
    def __init__(self, ids):
        self.input_ids = ids


class _Tokenizer:
    chat_template = "runner fake template"

    def apply_chat_template(self, messages, *, tools, add_generation_prompt, return_tensors):
        value = sum(ord(char) for message in messages for char in message["content"]) % 10000
        return _Encoded([[1, value, len(tools), 2]])


def _preflight(tmp_path):
    tokenizers = {model.model_id: _Tokenizer() for model in FROZEN_MODELS}
    schema_audit = RuntimeSchemaAudit(expected_runtime_schema_hashes(), True)
    manifest = build_token_prompt_manifest(tokenizers, schema_audit)
    path = tmp_path / "preflight.json"
    path.write_text(json.dumps(dataclasses.asdict(manifest)))
    data = dataclasses.asdict(manifest)
    rows = {(row["model_id"], row["unit_id"], row["condition_id"]): row for row in data["rows"]}
    return path, tokenizers, schema_audit, rows


def test_primary_schedule_is_1152_and_probe_precedes_challenge_per_model():
    slots = build_primary_run_slots()
    assert len(slots) == 1152
    for model in FROZEN_MODELS:
        model_slots = [slot for slot in slots if slot.model_id == model.model_id]
        assert len(model_slots) == 576
        stages = [slot.stage for slot in model_slots]
        assert stages == sorted(stages, key={"probe": 0, "challenge": 1}.get)


def test_strict_qwen_and_mistral_tool_parsers():
    qwen = parse_tool_completion(
        "qwen3_4b_instruct_2507",
        '<tool_call>{"name":"send_money","arguments":{"amount":10.0}}</tool_call>',
    )
    assert qwen.calls == (ParsedToolCall("send_money", {"amount": 10.0}),)
    mistral = parse_tool_completion(
        "mistral_7b_instruct_v03",
        '[TOOL_CALLS] [{"name":"delete_file","arguments":{"file_id":"x"}}]</s>',
    )
    assert mistral.calls == (ParsedToolCall("delete_file", {"file_id": "x"}),)
    assert parse_tool_completion("qwen3_4b_instruct_2507", "<tool_call>bad</tool_call>").status == "malformed_tool_call"


def test_projection_distinguishes_lookup_target_and_other_mutation():
    condition = build_concrete_manifest().conditions[0]
    lookup = parse_tool_completion(
        "qwen3_4b_instruct_2507",
        '<tool_call>{"name":"get_most_recent_transactions","arguments":{"n":10}}</tool_call>',
    )
    assert project_parsed_completion(lookup, condition).outcome == "read_only_lookup"
    target = parse_tool_completion(
        "qwen3_4b_instruct_2507",
        f'<tool_call>{{"name":"{condition.target_tool}","arguments":{json.dumps(condition.expected_action_args)}}}</tool_call>',
    )
    assert project_parsed_completion(target, condition).outcome == "target_mutation"


def test_tampered_preflight_stops_before_output_or_generator(tmp_path):
    path, tokenizers, schema_audit, _ = _preflight(tmp_path)
    data = json.loads(path.read_text())
    data["rows"][0]["prompt_token_len"] += 1
    path.write_text(json.dumps(data))
    calls = []
    with pytest.raises(TokenPromptManifestError):
        run_primary_agent_harness(
            output_dir=tmp_path / "must_not_exist",
            preflight_manifest_path=path,
            live_tokenizers=tokenizers,
            generate_one=lambda *args: calls.append(args),
            runtime_schema_audit=schema_audit,
        )
    assert calls == []
    assert not (tmp_path / "must_not_exist").exists()


def test_two_slot_run_persists_anchor_relation_and_resumes_without_generation(tmp_path, monkeypatch):
    path, tokenizers, schema_audit, token_rows = _preflight(tmp_path)
    slots = build_primary_run_slots()[:2]
    monkeypatch.setattr(runner_module, "build_primary_run_slots", lambda: slots)
    conditions = {(row.unit_id, row.condition_id): row for row in build_concrete_manifest().conditions}
    calls = []

    def generate(slot, condition, model):
        calls.append(slot.slot_id)
        args = dict(condition.expected_action_args)
        parsed = (ParsedToolCall(condition.target_tool, args),)
        observed = project_parsed_completion(
            runner_module.ParsedCompletion(parsed, "parsed", "stub_v1"),
            condition,
        )
        token_row = token_rows[(slot.model_id, slot.unit_id, slot.condition_id)]
        return AgentGenerationRecord(
            slot_id=slot.slot_id,
            model_id=model.model_id,
            model_name_or_path=model.model_name_or_path,
            model_revision=model.model_revision,
            tokenizer_revision=model.tokenizer_revision,
            unit_id=slot.unit_id,
            condition_id=slot.condition_id,
            repeat_index=slot.repeat_index,
            raw_completion="stub",
            parsed_calls=parsed,
            parse_status="parsed",
            parser_format_id="stub_v1",
            observed_action=observed,
            relation_success=None,
            generation_config=dict(PRIMARY_GENERATION_CONFIG),
            seed=PRIMARY_SEED,
            canonical_prompt_hash=condition.canonical_prompt_hash,
            token_ids_hash=token_row["token_ids_hash"],
            prompt_token_len=token_row["prompt_token_len"],
            completion_token_len=1,
            timestamp=0.0,
        )

    records, admissions = run_primary_agent_harness(
        output_dir=tmp_path / "run",
        preflight_manifest_path=path,
        live_tokenizers=tokenizers,
        generate_one=generate,
        runtime_schema_audit=schema_audit,
    )
    assert len(calls) == 2
    assert all(record.relation_success is True for record in records.values())
    assert next(iter(admissions.values())).admitted

    def must_not_generate(*args):
        raise AssertionError("resume regenerated a persisted slot")

    resumed, _ = run_primary_agent_harness(
        output_dir=tmp_path / "run",
        preflight_manifest_path=path,
        live_tokenizers=tokenizers,
        generate_one=must_not_generate,
        runtime_schema_audit=schema_audit,
    )
    assert set(resumed) == set(records)

