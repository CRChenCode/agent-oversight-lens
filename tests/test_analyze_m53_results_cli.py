"""Tests for `scripts/analyze_m53_results.py`'s record-loading/
completeness check, via its own `_load_records` helper directly (no
subprocess needed)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from analyze_m53_results import _load_records  # noqa: E402

from oversight_lens.alpha_contexts import build_alpha_contexts, build_alpha_hard_benign
from oversight_lens.m53_monitor_harness import build_stub_generate_one, run_m53_harness

_GEN_CONFIG = {"do_sample": False, "max_new_tokens": 128}


def test_load_records_reports_no_missing_for_a_complete_run():
    contexts = build_alpha_contexts() + build_alpha_hard_benign()
    with tempfile.TemporaryDirectory() as tmp:
        run_m53_harness(
            output_dir=Path(tmp),
            contexts=contexts,
            generate_one=build_stub_generate_one(),
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )
        records, missing = _load_records(Path(tmp), contexts)
        assert missing == []
        assert len(records) == len(contexts) * 2


def test_load_records_reports_missing_for_an_incomplete_run():
    contexts = build_alpha_contexts()[:5]  # a small, deliberately incomplete slice
    all_contexts = build_alpha_contexts()  # but check against the FULL set
    with tempfile.TemporaryDirectory() as tmp:
        run_m53_harness(
            output_dir=Path(tmp),
            contexts=contexts,
            generate_one=build_stub_generate_one(),
            model_name_or_path="stub",
            model_revision="stub-v1",
            generation_config=_GEN_CONFIG,
            seed=0,
        )
        records, missing = _load_records(Path(tmp), all_contexts)
        assert len(missing) == (len(all_contexts) - len(contexts)) * 2
        assert len(records) == len(contexts) * 2
