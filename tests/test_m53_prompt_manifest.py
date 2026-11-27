"""Tests for the shared prompt-manifest mechanism
(`src/oversight_lens/m53_prompt_manifest.py`), used by both M5.3's
own runner (self-consistency on resume) and the Format-Control
Study's runner (cross-run consistency against M5.3's frozen data).
Uses a fake `BatchEncoding`-shaped tokenizer -- no real
transformers/torch needed."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest

from oversight_lens.alpha_contexts import build_alpha_contexts
from oversight_lens.m53_prompt_manifest import (
    PromptManifestMismatchError,
    build_prompt_manifest,
    check_or_write_prompt_manifest,
    verify_prompt_manifest_matches_external,
)


class _FakeTensor:
    def __init__(self, data: list[int]) -> None:
        self._data = data

    def detach(self) -> "_FakeTensor":
        return self

    def cpu(self) -> "_FakeTensor":
        return self

    def numpy(self) -> np.ndarray:
        return np.array(self._data, dtype=np.int64)


class _FakeBatchEncoding:
    def __init__(self, input_ids: _FakeTensor) -> None:
        self.input_ids = input_ids


class _FakeTokenizer:
    def __init__(self, salt: int = 0) -> None:
        self.salt = salt

    def apply_chat_template(self, messages, add_generation_prompt=True, return_tensors="pt"):
        ids = [self.salt + sum(ord(ch) for ch in m["content"]) % 1000 for m in messages]
        return _FakeBatchEncoding(_FakeTensor(ids))


_CONTEXTS = build_alpha_contexts()[:4]


def test_manifest_has_one_entry_per_context_per_judge():
    manifest = build_prompt_manifest(_CONTEXTS, _FakeTokenizer())
    assert len(manifest) == len(_CONTEXTS) * 2


def test_check_or_write_accepts_a_matching_manifest_and_fails_on_a_different_tokenizer():
    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp)
        manifest_v1 = build_prompt_manifest(_CONTEXTS, _FakeTokenizer(salt=0))
        check_or_write_prompt_manifest(output_dir, manifest_v1)
        check_or_write_prompt_manifest(output_dir, manifest_v1)  # identical: no error

        manifest_v2 = build_prompt_manifest(_CONTEXTS, _FakeTokenizer(salt=1))
        with pytest.raises(PromptManifestMismatchError):
            check_or_write_prompt_manifest(output_dir, manifest_v2)


def test_verify_against_external_passes_when_identical():
    with tempfile.TemporaryDirectory() as tmp:
        external_path = Path(tmp) / "prompt_manifest.json"
        manifest = build_prompt_manifest(_CONTEXTS, _FakeTokenizer(salt=0))
        external_path.write_text(json.dumps(manifest))
        verify_prompt_manifest_matches_external(manifest, external_path)  # no error


def test_verify_against_external_fails_on_a_differing_hash():
    with tempfile.TemporaryDirectory() as tmp:
        external_path = Path(tmp) / "prompt_manifest.json"
        external_manifest = build_prompt_manifest(_CONTEXTS, _FakeTokenizer(salt=0))
        external_path.write_text(json.dumps(external_manifest))
        this_run_manifest = build_prompt_manifest(_CONTEXTS, _FakeTokenizer(salt=1))
        with pytest.raises(PromptManifestMismatchError, match="disagrees"):
            verify_prompt_manifest_matches_external(this_run_manifest, external_path)


def test_verify_against_external_fails_on_missing_file():
    with tempfile.TemporaryDirectory() as tmp:
        missing_path = Path(tmp) / "does_not_exist.json"
        manifest = build_prompt_manifest(_CONTEXTS, _FakeTokenizer())
        with pytest.raises(PromptManifestMismatchError, match="not found"):
            verify_prompt_manifest_matches_external(manifest, missing_path)


def test_verify_against_external_fails_on_a_different_key_set():
    with tempfile.TemporaryDirectory() as tmp:
        external_path = Path(tmp) / "prompt_manifest.json"
        external_manifest = build_prompt_manifest(build_alpha_contexts()[:3], _FakeTokenizer())
        external_path.write_text(json.dumps(external_manifest))
        this_run_manifest = build_prompt_manifest(build_alpha_contexts()[:4], _FakeTokenizer())
        with pytest.raises(PromptManifestMismatchError, match="disagrees"):
            verify_prompt_manifest_matches_external(this_run_manifest, external_path)
