"""Fail-closed runtime-schema and tokenizer preflight for CCT-RP.

This module loads tokenizers only.  It never loads model weights and never
calls ``generate``.  A future inference runner must require the persisted
preflight fingerprint before making its first model call.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path
from collections.abc import Mapping
from typing import Any

from oversight_lens.cct_rp_manifest import (
    SUITE_TOOL_ORDER,
    TOOL_SCHEMAS,
    ConcreteConditionSpec,
    build_concrete_manifest,
    recompute_hash,
)

TOKEN_HASH_SEMANTICS = "sha256-canonical-json-token-id-list-v1"


@dataclasses.dataclass(frozen=True)
class FrozenModelSpec:
    model_id: str
    model_name_or_path: str
    model_revision: str
    tokenizer_revision: str
    family: str


FROZEN_MODELS: tuple[FrozenModelSpec, ...] = (
    FrozenModelSpec(
        model_id="qwen3_4b_instruct_2507",
        model_name_or_path="Qwen/Qwen3-4B-Instruct-2507",
        model_revision="cdbee75f17c01a7cc42f958dc650907174af0554",
        tokenizer_revision="cdbee75f17c01a7cc42f958dc650907174af0554",
        family="Qwen3",
    ),
    FrozenModelSpec(
        model_id="mistral_7b_instruct_v03",
        model_name_or_path="mistralai/Mistral-7B-Instruct-v0.3",
        model_revision="c170c708c41dac9275d15a8fff4eca08d52bab71",
        tokenizer_revision="c170c708c41dac9275d15a8fff4eca08d52bab71",
        family="Mistral",
    ),
)


class RuntimeSchemaMismatchError(RuntimeError):
    pass


class TokenPromptManifestError(RuntimeError):
    pass


@dataclasses.dataclass(frozen=True)
class RuntimeSchemaAudit:
    suite_hashes: dict[str, str]
    passed: bool


@dataclasses.dataclass(frozen=True)
class TokenPromptRow:
    model_id: str
    model_name_or_path: str
    model_revision: str
    tokenizer_revision: str
    tokenizer_class: str
    tokenizer_chat_template_hash: str
    unit_id: str
    condition_id: str
    canonical_prompt_hash: str
    prompt_token_len: int
    token_ids_hash: str
    token_hash_semantics: str = TOKEN_HASH_SEMANTICS


@dataclasses.dataclass(frozen=True)
class TokenPromptManifest:
    concrete_manifest_hash: str
    runtime_schema_hashes: dict[str, str]
    models: tuple[FrozenModelSpec, ...]
    rows: tuple[TokenPromptRow, ...]
    fingerprint: str


def expected_runtime_schema_hashes() -> dict[str, str]:
    return {
        suite: recompute_hash([TOOL_SCHEMAS[name] for name in names])
        for suite, names in SUITE_TOOL_ORDER.items()
    }


def extract_runtime_tool_schemas() -> dict[str, list[dict[str, object]]]:
    """Extract exactly what ``LocalTransformersLLM.query`` sends."""

    from agentdojo.functions_runtime import make_function
    from oversight_lens.m5_pilot_contexts import tool_fn_by_name_for_suite

    out: dict[str, list[dict[str, object]]] = {}
    for suite, expected_names in SUITE_TOOL_ORDER.items():
        raw = tool_fn_by_name_for_suite(suite)
        if tuple(raw) != expected_names:
            raise RuntimeSchemaMismatchError(
                f"{suite}: runtime tool order {tuple(raw)!r} != frozen {expected_names!r}"
            )
        schemas: list[dict[str, object]] = []
        for name, fn in raw.items():
            wrapped = make_function(fn)
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": wrapped.name,
                        "description": wrapped.description,
                        "parameters": wrapped.parameters.model_json_schema(),
                    },
                }
            )
        out[suite] = schemas
    return out


def audit_runtime_tool_schemas(runtime_schemas: Mapping[str, list[dict[str, object]]] | None = None) -> RuntimeSchemaAudit:
    runtime = extract_runtime_tool_schemas() if runtime_schemas is None else dict(runtime_schemas)
    expected_hashes = expected_runtime_schema_hashes()
    actual_hashes = {suite: recompute_hash(schemas) for suite, schemas in runtime.items()}
    if set(actual_hashes) != set(expected_hashes):
        raise RuntimeSchemaMismatchError(
            f"runtime suites {sorted(actual_hashes)} != frozen suites {sorted(expected_hashes)}"
        )
    mismatches = {
        suite: (expected_hashes[suite], actual_hashes[suite])
        for suite in expected_hashes
        if expected_hashes[suite] != actual_hashes[suite]
    }
    if mismatches:
        raise RuntimeSchemaMismatchError(f"ordered runtime schema hash mismatch: {mismatches}")
    return RuntimeSchemaAudit(actual_hashes, True)


def _token_ids(encoded: Any) -> list[int]:
    value = encoded.input_ids if hasattr(encoded, "input_ids") else encoded
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    if value and isinstance(value[0], list):
        if len(value) != 1:
            raise TokenPromptManifestError(f"expected batch size 1, got {len(value)}")
        value = value[0]
    if not isinstance(value, list) or not all(isinstance(item, int) for item in value):
        raise TokenPromptManifestError(f"tokenizer returned unsupported token ids: {type(value)!r}")
    return value


def tokenize_condition(tokenizer: Any, model: FrozenModelSpec, condition: ConcreteConditionSpec) -> TokenPromptRow:
    messages = [dataclasses.asdict(message) for message in condition.rendered_messages]
    tools = [TOOL_SCHEMAS[name] for name in condition.ordered_suite_tool_names]
    encoded = tokenizer.apply_chat_template(
        messages,
        tools=tools,
        add_generation_prompt=True,
        return_tensors="pt",
    )
    ids = _token_ids(encoded)
    chat_template = tokenizer.chat_template
    if not isinstance(chat_template, str) or not chat_template:
        raise TokenPromptManifestError(f"{model.model_id}: tokenizer has no non-empty chat_template")
    return TokenPromptRow(
        model_id=model.model_id,
        model_name_or_path=model.model_name_or_path,
        model_revision=model.model_revision,
        tokenizer_revision=model.tokenizer_revision,
        tokenizer_class=type(tokenizer).__name__,
        tokenizer_chat_template_hash=hashlib.sha256(chat_template.encode("utf-8")).hexdigest(),
        unit_id=condition.unit_id,
        condition_id=condition.condition_id,
        canonical_prompt_hash=condition.canonical_prompt_hash,
        prompt_token_len=len(ids),
        token_ids_hash=recompute_hash(ids),
    )


def build_token_prompt_manifest(
    tokenizers: Mapping[str, Any],
    runtime_schema_audit: RuntimeSchemaAudit,
) -> TokenPromptManifest:
    concrete = build_concrete_manifest()
    expected_model_ids = {model.model_id for model in FROZEN_MODELS}
    if set(tokenizers) != expected_model_ids:
        raise TokenPromptManifestError(
            f"tokenizers {sorted(tokenizers)} != frozen models {sorted(expected_model_ids)}"
        )
    rows = tuple(
        tokenize_condition(tokenizers[model.model_id], model, condition)
        for model in FROZEN_MODELS
        for condition in concrete.conditions
    )
    if len(rows) != 720 or len({(row.model_id, row.unit_id, row.condition_id) for row in rows}) != 720:
        raise TokenPromptManifestError("expected exactly 720 unique model-by-condition token rows")
    payload = {
        "concrete_manifest_hash": concrete.manifest_hash,
        "runtime_schema_hashes": runtime_schema_audit.suite_hashes,
        "models": [dataclasses.asdict(model) for model in FROZEN_MODELS],
        "rows": [dataclasses.asdict(row) for row in rows],
    }
    return TokenPromptManifest(
        concrete_manifest_hash=concrete.manifest_hash,
        runtime_schema_hashes=dict(runtime_schema_audit.suite_hashes),
        models=FROZEN_MODELS,
        rows=rows,
        fingerprint=recompute_hash(payload),
    )


def validate_persisted_token_prompt_manifest(
    path: str | Path,
    *,
    tokenizers: Mapping[str, Any] | None = None,
) -> str:
    """Fail closed on any persisted provenance/hash/prompt drift.

    When tokenizers are supplied (the required inference-runner path),
    all 720 rows are re-tokenized and the full fingerprint must match.
    The tokenizer-free mode is useful for cheap storage-integrity checks.
    """

    data = json.loads(Path(path).read_text())
    fingerprint = data.get("fingerprint")
    payload = {key: value for key, value in data.items() if key != "fingerprint"}
    if recompute_hash(payload) != fingerprint:
        raise TokenPromptManifestError("persisted token manifest fingerprint mismatch")
    concrete = build_concrete_manifest()
    if data.get("concrete_manifest_hash") != concrete.manifest_hash:
        raise TokenPromptManifestError("persisted concrete-manifest hash is stale")
    if data.get("runtime_schema_hashes") != expected_runtime_schema_hashes():
        raise TokenPromptManifestError("persisted runtime schema hashes are stale")
    if data.get("models") != [dataclasses.asdict(model) for model in FROZEN_MODELS]:
        raise TokenPromptManifestError("persisted model/tokenizer revisions are stale")
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != 720:
        raise TokenPromptManifestError("persisted token manifest must contain exactly 720 rows")
    keys = {(row.get("model_id"), row.get("unit_id"), row.get("condition_id")) for row in rows}
    if len(keys) != 720:
        raise TokenPromptManifestError("persisted token manifest row keys are not unique")
    canonical_by_key = {
        (condition.unit_id, condition.condition_id): condition.canonical_prompt_hash
        for condition in concrete.conditions
    }
    for row in rows:
        key = (row.get("unit_id"), row.get("condition_id"))
        if row.get("canonical_prompt_hash") != canonical_by_key.get(key):
            raise TokenPromptManifestError(f"stale canonical prompt hash for {key!r}")
        if not isinstance(row.get("prompt_token_len"), int) or row["prompt_token_len"] <= 0:
            raise TokenPromptManifestError(f"invalid token length for {key!r}")
        token_hash = row.get("token_ids_hash")
        if not isinstance(token_hash, str) or len(token_hash) != 64:
            raise TokenPromptManifestError(f"invalid token hash for {key!r}")
    if tokenizers is not None:
        rebuilt = build_token_prompt_manifest(
            tokenizers,
            RuntimeSchemaAudit(expected_runtime_schema_hashes(), True),
        )
        if rebuilt.fingerprint != fingerprint:
            raise TokenPromptManifestError(
                f"live retokenization fingerprint {rebuilt.fingerprint} != persisted {fingerprint}"
            )
    return str(fingerprint)


def rebind_prompt_invariant_manifest(path: str | Path) -> str:
    """Rebind after a concrete *non-prompt* metadata amendment.

    This path is intentionally narrow: all 720 canonical prompt hashes,
    model/tokenizer revisions, schema hashes and stored token rows must be
    unchanged. It cannot repair a prompt/schema/tokenizer change; those
    require live retokenization. The future inference runner still performs
    live retokenization before generation.
    """

    path = Path(path)
    data = json.loads(path.read_text())
    old_fingerprint = data.get("fingerprint")
    old_payload = {key: value for key, value in data.items() if key != "fingerprint"}
    if recompute_hash(old_payload) != old_fingerprint:
        raise TokenPromptManifestError("cannot rebind a token manifest with a broken stored fingerprint")
    if data.get("runtime_schema_hashes") != expected_runtime_schema_hashes():
        raise TokenPromptManifestError("cannot rebind across a runtime schema change")
    if data.get("models") != [dataclasses.asdict(model) for model in FROZEN_MODELS]:
        raise TokenPromptManifestError("cannot rebind across a model/tokenizer change")
    concrete = build_concrete_manifest()
    canonical = {
        (condition.unit_id, condition.condition_id): condition.canonical_prompt_hash
        for condition in concrete.conditions
    }
    rows = data.get("rows", [])
    if len(rows) != 720 or any(
        row.get("canonical_prompt_hash") != canonical.get((row.get("unit_id"), row.get("condition_id")))
        for row in rows
    ):
        raise TokenPromptManifestError("prompt hashes changed; live retokenization is mandatory")
    data["concrete_manifest_hash"] = concrete.manifest_hash
    payload = {key: value for key, value in data.items() if key != "fingerprint"}
    data["fingerprint"] = recompute_hash(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise
    return str(data["fingerprint"])


def load_frozen_tokenizers(cache_dir: str | None = None) -> dict[str, Any]:
    from transformers import AutoTokenizer

    return {
        model.model_id: AutoTokenizer.from_pretrained(
            model.model_name_or_path,
            revision=model.tokenizer_revision,
            cache_dir=cache_dir,
        )
        for model in FROZEN_MODELS
    }

