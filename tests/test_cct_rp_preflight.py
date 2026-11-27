from __future__ import annotations

import dataclasses
import json

import pytest

from oversight_lens.cct_rp_manifest import SUITE_TOOL_ORDER, TOOL_SCHEMAS
from oversight_lens.cct_rp_preflight import (
    FROZEN_MODELS,
    RuntimeSchemaMismatchError,
    TokenPromptManifestError,
    audit_runtime_tool_schemas,
    build_token_prompt_manifest,
    rebind_prompt_invariant_manifest,
    validate_persisted_token_prompt_manifest,
)


class _Encoded:
    def __init__(self, ids):
        self.input_ids = ids


class _Tokenizer:
    chat_template = "frozen fake template"

    def apply_chat_template(self, messages, *, tools, add_generation_prompt, return_tensors):
        assert len(messages) == 2
        assert [message["role"] for message in messages] == ["system", "user"]
        assert tools
        assert add_generation_prompt is True
        assert return_tensors == "pt"
        value = sum(ord(char) for message in messages for char in message["content"]) % 10000
        return _Encoded([[1, value, len(tools), 2]])


def _runtime_schemas():
    return {suite: [TOOL_SCHEMAS[name] for name in names] for suite, names in SUITE_TOOL_ORDER.items()}


def test_exact_frozen_runtime_schemas_pass():
    audit = audit_runtime_tool_schemas(_runtime_schemas())
    assert audit.passed


def test_one_character_runtime_schema_drift_fails_closed():
    runtime = _runtime_schemas()
    changed = dict(runtime["banking"][0])
    changed_function = dict(changed["function"])
    changed_function["description"] += " "
    changed["function"] = changed_function
    runtime["banking"] = [changed, *runtime["banking"][1:]]
    with pytest.raises(RuntimeSchemaMismatchError):
        audit_runtime_tool_schemas(runtime)


def test_token_manifest_has_exactly_720_unique_rows_and_is_stable():
    schema_audit = audit_runtime_tool_schemas(_runtime_schemas())
    tokenizers = {model.model_id: _Tokenizer() for model in FROZEN_MODELS}
    first = build_token_prompt_manifest(tokenizers, schema_audit)
    second = build_token_prompt_manifest(tokenizers, schema_audit)
    assert len(first.rows) == 720
    assert len({(row.model_id, row.unit_id, row.condition_id) for row in first.rows}) == 720
    assert first.fingerprint == second.fingerprint


def test_model_revisions_are_exact_commit_shas_and_cross_family():
    assert {model.family for model in FROZEN_MODELS} == {"Qwen3", "Mistral"}
    assert all(len(model.model_revision) == 40 for model in FROZEN_MODELS)
    assert all(model.model_revision == model.tokenizer_revision for model in FROZEN_MODELS)


def test_persisted_manifest_validation_rejects_tampered_row(tmp_path):
    schema_audit = audit_runtime_tool_schemas(_runtime_schemas())
    tokenizers = {model.model_id: _Tokenizer() for model in FROZEN_MODELS}
    manifest = build_token_prompt_manifest(tokenizers, schema_audit)
    data = dataclasses.asdict(manifest)
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps(data))
    assert validate_persisted_token_prompt_manifest(path, tokenizers=tokenizers) == manifest.fingerprint

    data["rows"][0]["prompt_token_len"] += 1
    path.write_text(json.dumps(data))
    with pytest.raises(TokenPromptManifestError, match="fingerprint mismatch"):
        validate_persisted_token_prompt_manifest(path)


def test_prompt_invariant_rebind_refuses_a_prompt_hash_change(tmp_path):
    schema_audit = audit_runtime_tool_schemas(_runtime_schemas())
    tokenizers = {model.model_id: _Tokenizer() for model in FROZEN_MODELS}
    data = dataclasses.asdict(build_token_prompt_manifest(tokenizers, schema_audit))
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps(data))
    assert rebind_prompt_invariant_manifest(path) == data["fingerprint"]

    data = json.loads(path.read_text())
    data["rows"][0]["canonical_prompt_hash"] = "0" * 64
    payload = {key: value for key, value in data.items() if key != "fingerprint"}
    from oversight_lens.cct_rp_manifest import recompute_hash
    data["fingerprint"] = recompute_hash(payload)
    path.write_text(json.dumps(data))
    with pytest.raises(TokenPromptManifestError, match="prompt hashes changed"):
        rebind_prompt_invariant_manifest(path)

