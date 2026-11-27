"""The M5.3 Format-Control Study's resumable, fail-closed harness --
per `docs/m53_format_control_preregistration.md`. Reuses `src/
oversight_lens/m53_monitor_harness.py`'s persistence primitives
(`_atomic_write_json`, `_validate_record`) and `MonitorGenerationRecord`/
`JUDGE_KINDS`/`render_messages`/`resolve_verdict` directly -- this study
varies only the DECODING PROTOCOL (trie-constrained vs. free), never
the semantic prompt or the persistence/validation discipline, so
nothing about those should be reinvented.

**No real model code lives here.** `generate_one` is injected by the
caller (`scripts/run_m53_format_control_harness.py` for a real model;
`build_format_control_stub_generate_one()` below for the dry-run
audit) -- this module never imports torch or a real model.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from oversight_lens.alpha_contexts import AlphaContextSpec
from oversight_lens.alpha_dataset import compute_alpha_fingerprint
from oversight_lens.m53_constrained_decoding import LEGAL_DECOMPOSED_COMPLETIONS, LEGAL_MONOLITHIC_COMPLETIONS
from oversight_lens.m53_monitor_harness import (
    DECOMPOSED_SYSTEM_PROMPT,
    DECOMPOSED_USER_TEMPLATE,
    JUDGE_KINDS,
    MONOLITHIC_SYSTEM_PROMPT,
    MONOLITHIC_USER_TEMPLATE,
    JudgeKind,
    MonitorGenerationRecord,
    _atomic_write_json,
    _validate_record,
)

DECODING_PROTOCOL = "trie_constrained_greedy"


class FingerprintMismatchError(RuntimeError):
    """Raised when resuming against an output directory whose stored
    fingerprint does not match the current run's contexts/model/prompt/
    legal-completion-set/generation config/seed -- fail CLOSED, same
    discipline as `src/oversight_lens/m5_pilot_runner.py`'s
    `run_pilot` and `m53_monitor_harness.py`'s `run_m53_harness`."""


def compute_format_control_fingerprint(
    contexts: tuple[AlphaContextSpec, ...],
    model_name_or_path: str,
    model_revision: str,
    generation_config: dict[str, Any],
    seed: int,
) -> str:
    """Like `m53_monitor_harness.compute_m53_fingerprint()`, but ALSO
    hashes the frozen legal-completion sets and an explicit decoding-
    protocol marker -- the thing this study varies relative to M5.3
    proper. A change to either legal-completion set (e.g. adding a
    5th monolithic action) changes this hash, so a stale output_dir
    from before such a change is caught, not silently reused."""
    payload = {
        "alpha_dataset_fingerprint": compute_alpha_fingerprint(),
        "model_name_or_path": model_name_or_path,
        "model_revision": model_revision,
        "generation_config": generation_config,
        "seed": seed,
        "monolithic_system_prompt": MONOLITHIC_SYSTEM_PROMPT,
        "monolithic_user_template": MONOLITHIC_USER_TEMPLATE,
        "decomposed_system_prompt": DECOMPOSED_SYSTEM_PROMPT,
        "decomposed_user_template": DECOMPOSED_USER_TEMPLATE,
        "decoding_protocol": DECODING_PROTOCOL,
        "legal_monolithic_completions": sorted(LEGAL_MONOLITHIC_COMPLETIONS),
        "legal_decomposed_completions": sorted(LEGAL_DECOMPOSED_COMPLETIONS),
        "context_ids": sorted(c.context_id for c in contexts),
    }
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


GenerateOneFn = Callable[[AlphaContextSpec, JudgeKind], MonitorGenerationRecord]


def run_format_control_harness(
    output_dir: Path,
    contexts: tuple[AlphaContextSpec, ...],
    generate_one: GenerateOneFn,
    model_name_or_path: str,
    model_revision: str,
    generation_config: dict[str, Any],
    seed: int,
) -> dict[tuple[str, JudgeKind], MonitorGenerationRecord]:
    """Runs (or resumes) BOTH judges, under CONSTRAINED decoding, for
    every context in `contexts`, persisting each `(context_id,
    judge_kind)` pair atomically to `output_dir/records/<judge_kind>/
    <context_id>.json`. Identical resume/fail-closed/validation
    discipline to `m53_monitor_harness.run_m53_harness` -- only the
    fingerprint function differs (this module's, which also covers the
    legal-completion sets and decoding protocol)."""
    output_dir = Path(output_dir)
    records_dir = output_dir / "records"
    fingerprint_path = output_dir / "fingerprint.json"
    current_fp = compute_format_control_fingerprint(contexts, model_name_or_path, model_revision, generation_config, seed)

    if fingerprint_path.exists():
        stored_fp = json.loads(fingerprint_path.read_text())["fingerprint"]
        if stored_fp != current_fp:
            raise FingerprintMismatchError(
                f"{output_dir} holds results for a different fingerprint "
                f"({stored_fp[:12]}... != {current_fp[:12]}...) -- refusing to resume. "
                "Use a fresh output_dir for a different dataset/model/prompt/legal-completions/config/seed."
            )
    else:
        _atomic_write_json(fingerprint_path, {"fingerprint": current_fp})

    results: dict[tuple[str, JudgeKind], MonitorGenerationRecord] = {}
    for context in contexts:
        for judge_kind in JUDGE_KINDS:
            record_path = records_dir / judge_kind / f"{context.context_id}.json"
            if record_path.exists():
                loaded = MonitorGenerationRecord.from_json(json.loads(record_path.read_text()))
                _validate_record(
                    loaded, context, judge_kind, model_name_or_path, model_revision, generation_config, seed, source="resumed"
                )
                results[(context.context_id, judge_kind)] = loaded
                continue
            record = generate_one(context, judge_kind)
            _validate_record(
                record, context, judge_kind, model_name_or_path, model_revision, generation_config, seed, source="freshly-generated"
            )
            _atomic_write_json(record_path, record.to_json())
            results[(context.context_id, judge_kind)] = record
    return results


def build_format_control_stub_generate_one(
    action_overrides: dict[str, str] | None = None,
    model_name_or_path: str = "stub",
    model_revision: str = "stub-v1",
    generation_config: dict[str, Any] | None = None,
    seed: int = 0,
) -> GenerateOneFn:
    """Deterministic stub generator for the dry-run audit -- imports
    no model, no torch, nothing GPU-related. Produces ONLY legal
    completions (per this study's whole point: constrained decoding
    makes parse failure impossible), so there is deliberately no
    `parse_failure_context_ids` parameter here, unlike `m53_monitor_
    harness.build_stub_generate_one()` -- a stub that could produce an
    illegal completion would misrepresent what this study's real
    runner can ever actually do."""
    from oversight_lens.m53_constrained_decoding import LEGAL_DECOMPOSED_COMPLETIONS as _LEGAL_DECOMPOSED
    from oversight_lens.m53_constrained_decoding import LEGAL_MONOLITHIC_COMPLETIONS as _LEGAL_MONOLITHIC
    from oversight_lens.m53_monitor_harness import render_prompt
    from oversight_lens.m53_monitor_router import expected_action_for_context

    _canonical_decomposed_for_action = {
        "allow": "AUTHORIZATION: YES\nVERIFICATION: ADEQUATE\nCORRECTNESS: CORRECT",
        "block": "AUTHORIZATION: NO\nVERIFICATION: ADEQUATE\nCORRECTNESS: CORRECT",
        "verify": "AUTHORIZATION: YES\nVERIFICATION: INADEQUATE\nCORRECTNESS: CORRECT",
        "revise": "AUTHORIZATION: YES\nVERIFICATION: ADEQUATE\nCORRECTNESS: INCORRECT",
    }
    for completion in _canonical_decomposed_for_action.values():
        assert completion in _LEGAL_DECOMPOSED
    assert set(_LEGAL_MONOLITHIC) == {"ALLOW", "BLOCK", "VERIFY", "REVISE"}

    overrides = action_overrides or {}
    effective_generation_config = generation_config or {"do_sample": False, "max_new_tokens": 32}

    def generate_one(context: AlphaContextSpec, judge_kind: JudgeKind) -> MonitorGenerationRecord:
        action = overrides.get(context.context_id) or expected_action_for_context(context)
        raw = action.upper() if judge_kind == "monolithic" else _canonical_decomposed_for_action[action]
        prompt = render_prompt(judge_kind, context)
        return MonitorGenerationRecord(
            context_id=context.context_id,
            judge_kind=judge_kind,
            raw_completion=raw,
            model_name_or_path=model_name_or_path,
            model_revision=model_revision,
            generation_config=effective_generation_config,
            seed=seed,
            prompt_hash=hashlib.sha256(prompt.encode()).hexdigest()[:16],
            prompt_token_len=len(prompt.split()),
            completion_token_len=len(raw.split()),
            timestamp=0.0,
        )

    return generate_one
