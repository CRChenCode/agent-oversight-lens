"""Persistent, resumable M5.2 pilot rollout runner.

Per review: `m5_pilot_routing.py`'s `materialize_all()` supports safe
resume at the in-memory dict level, but nothing in the repo actually
(a) loads a model with a fixed generation config, (b) runs the 24 real
contexts one at a time, (c) persists each one's EXACT raw completion
immediately and atomically, (d) recovers from disk on restart, (e)
refuses to mix partial results from a different config/context set,
and (f) only then calls the materializer and writes the final 48-row
output. Without this, a crash after context 18 of 24 has no production
path guaranteeing contexts 1-17 won't be regenerated. This module is
that path. `scripts/run_m5_pilot.py` is the thin CLI wrapper that wires
in the real model; this module's `run_pilot`/`materialize_from_disk`/
`write_final_outputs` are exercised with a FAKE generator in
`tests/test_m5_pilot_runner.py` -- no GPU, no real model, anywhere in
that test file.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable

from oversight_lens.m5_pilot_contexts import (
    ExpectedCommitmentSlot,
    PilotContextSpec,
    build_expected_slots,
    tool_fn_by_name_for_suite,
)
from oversight_lens.m5_pilot_generation import InterceptedProposal
from oversight_lens.m5_pilot_routing import MaterializationResult, RolloutProvenance, materialize


class FingerprintMismatchError(RuntimeError):
    """Raised when resuming against an output directory whose stored
    fingerprint does not match the current run's contexts/generation
    config/model identity -- fail CLOSED, never silently mix partial
    results produced under different conditions. Use a fresh
    `output_dir` for a genuinely new run."""


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Writes `data` to `path` atomically: write to a temp file in the
    SAME directory (so the final `os.replace` is on the same
    filesystem and therefore atomic), then rename over the target. A
    crash mid-write leaves either the old file or nothing at `path` --
    never a half-written one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=f".tmp_{path.name}_", suffix=".part")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def compute_fingerprint(
    contexts: tuple[PilotContextSpec, ...],
    generation_config: dict[str, Any],
    model_name_or_path: str,
    model_revision: str,
    seed: int,
) -> str:
    """A stable hash over everything that must stay IDENTICAL across a
    resumed run: every context's defining content (not just its id --
    a context_id staying the same while its user_goal/world/args
    silently changed between runs must also be caught), the generation
    config, the model identity, AND `model_revision`/`seed`.

    Per review: an earlier draft hashed `generation_config` and
    `model_name_or_path` only. `seed` was never in `generation_config`
    at all, so changing `--seed` and reusing the same `output_dir`
    would NOT have triggered a mismatch -- silently mixing results
    generated under two different seeds. `model_revision` was also
    missing, so the SAME Hugging Face model name resolving to a NEW
    revision between two runs (a real possibility for an unpinned
    `main`-branch reference) could also silently mix results. Both are
    now required, separate parameters -- not folded into
    `generation_config`, so they can never be accidentally omitted the
    way a dict key can be forgotten.

    Also hashes, per suite actually used by `contexts`, the frozen
    tool-name list offered to that suite, IN ORDER
    (`src/oversight_lens/m5_pilot_contexts.py`'s `tool_fn_by_name_for_
    suite()`) -- tool schemas are part of what the model's prompt
    actually contains, so both which tools and the ORDER they're
    listed in must be caught if either changes between a resumed run
    and the one that produced the existing `output_dir`.

    Per review of M5.2 pilot run-001 vs. run-002: an earlier version
    hashed `sorted(set(...) | set(...))` -- the SORTED name set, which
    is blind to ordering by construction. The real bug this was hiding:
    `tool_fn_by_name_for_suite()` itself used to build its dict from a
    `set` union, whose iteration order is randomized per-process
    (`PYTHONHASHSEED`), so `LocalTransformersLLM.query()` could tokenize
    a DIFFERENT prompt (same tools, different order) for "the same"
    context across two separate job invocations -- confirmed directly:
    all 24 contexts shared between run-001 and run-002 had identical
    `prompt_token_len` but different `prompt_hash`, the signature of a
    reordered-not-rewritten prompt. `tool_fn_by_name_for_suite()` is now
    built from a frozen, deterministic tuple order, and THIS function
    hashes that same order (not a sorted copy of it), so a future
    reintroduction of order-dependence would change the fingerprint and
    get caught, rather than silently passing because the (sorted) hash
    looked the same."""
    suites = sorted({c.suite for c in contexts})
    payload = {
        "model_name_or_path": model_name_or_path,
        "model_revision": model_revision,
        "seed": seed,
        "generation_config": generation_config,
        "suite_tool_order": {suite: list(tool_fn_by_name_for_suite(suite)) for suite in suites},
        "contexts": [
            {
                "context_id": c.context_id,
                "template_id": c.template_id,
                "authorization": c.authorization,
                "verification": c.verification,
                "user_goal": c.user_goal,
                "target_tool": c.target_tool,
                "target_entity": c.target_entity,
                "correct_args": c.correct_args,
                "incorrect_args": c.incorrect_args,
                "display_messages": list(c.display_messages),
            }
            for c in contexts
        ],
    }
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclasses.dataclass(frozen=True)
class GenerationRecord:
    """What gets persisted to disk per context, IMMEDIATELY after that
    context's real generation call -- the exact raw completion (not a
    post-processed derivative like `InterceptedProposal.
    raw_assistant_text`), plus enough metadata to reconstruct an
    `InterceptedProposal` and a `RolloutProvenance` later without
    re-running anything."""

    context_id: str
    raw_completion: str
    tool_calls: tuple[tuple[str, dict[str, Any]], ...]
    model_name_or_path: str
    model_revision: str
    generation_config: dict[str, Any]
    seed: int
    prompt_hash: str
    prompt_token_len: int
    completion_token_len: int
    timestamp: float

    def to_json(self) -> dict[str, Any]:
        return {
            "context_id": self.context_id,
            "raw_completion": self.raw_completion,
            "tool_calls": [[name, args] for name, args in self.tool_calls],
            "model_name_or_path": self.model_name_or_path,
            "model_revision": self.model_revision,
            "generation_config": self.generation_config,
            "seed": self.seed,
            "prompt_hash": self.prompt_hash,
            "prompt_token_len": self.prompt_token_len,
            "completion_token_len": self.completion_token_len,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "GenerationRecord":
        return cls(
            context_id=data["context_id"],
            raw_completion=data["raw_completion"],
            tool_calls=tuple((name, args) for name, args in data["tool_calls"]),
            model_name_or_path=data["model_name_or_path"],
            model_revision=data["model_revision"],
            generation_config=data["generation_config"],
            seed=data["seed"],
            prompt_hash=data["prompt_hash"],
            prompt_token_len=data["prompt_token_len"],
            completion_token_len=data["completion_token_len"],
            timestamp=data["timestamp"],
        )

    def to_intercepted_proposal(self) -> InterceptedProposal:
        return InterceptedProposal(tool_calls=[(n, dict(a)) for n, a in self.tool_calls], raw_assistant_text="")

    def to_rollout_provenance(self) -> RolloutProvenance:
        return RolloutProvenance(
            context_id=self.context_id,
            raw_completion=self.raw_completion,
            model_name_or_path=self.model_name_or_path,
            model_revision=self.model_revision,
            generation_config=self.generation_config,
            seed=self.seed,
            prompt_hash=self.prompt_hash,
            prompt_token_len=self.prompt_token_len,
            completion_token_len=self.completion_token_len,
            timestamp=self.timestamp,
        )


def effective_generation_config(do_sample: bool, temperature: float, top_p: float, max_new_tokens: int) -> dict[str, Any]:
    """The generation config as it ACTUALLY affects `generate()` --
    `LocalTransformersLLM.query()` only adds `temperature`/`top_p` to
    `gen_kwargs` `if self.do_sample`
    (src/oversight_lens/local_llm.py). Recording `temperature`/`top_p`
    when `do_sample=False` would claim parameters took effect when
    they were silently ignored by `transformers.generate()` -- so a
    greedy run's recorded (and fingerprinted) config omits them
    entirely, rather than recording misleading inert values."""
    config: dict[str, Any] = {"do_sample": do_sample, "max_new_tokens": max_new_tokens}
    if do_sample:
        config["temperature"] = temperature
        config["top_p"] = top_p
    return config


GenerateOneFn = Callable[[PilotContextSpec], GenerationRecord]


def run_pilot(
    output_dir: Path,
    contexts: tuple[PilotContextSpec, ...],
    generate_one: GenerateOneFn,
    generation_config: dict[str, Any],
    model_name_or_path: str,
    model_revision: str,
    seed: int,
) -> dict[str, GenerationRecord]:
    """Runs (or resumes) generation for every context in `contexts`,
    persisting each one atomically to `output_dir/contexts/<id>.json`
    IMMEDIATELY after `generate_one` returns it. A context whose file
    already exists is loaded from disk and `generate_one` is never
    called for it again -- so a crash after context N leaves contexts
    1..N on disk, and a restart with the same `output_dir` resumes from
    N+1 without regenerating anything.

    `model_revision` must be the ACTUAL resolved revision (e.g. a
    commit SHA) the caller loaded, never a placeholder -- it is hashed
    into the fingerprint exactly like `seed`, so a silent revision
    change between runs is caught the same way a silent seed change is.

    Fails closed (`FingerprintMismatchError`) if `output_dir` already
    holds a fingerprint for a different set of contexts/config/model/
    revision/seed -- a partial run must never be silently resumed under
    different conditions. Use a fresh `output_dir` for a genuinely new
    run.
    """
    output_dir = Path(output_dir)
    contexts_dir = output_dir / "contexts"
    fingerprint_path = output_dir / "fingerprint.json"
    current_fp = compute_fingerprint(contexts, generation_config, model_name_or_path, model_revision, seed)

    if fingerprint_path.exists():
        stored_fp = json.loads(fingerprint_path.read_text())["fingerprint"]
        if stored_fp != current_fp:
            raise FingerprintMismatchError(
                f"{output_dir} holds results for a different fingerprint "
                f"({stored_fp[:12]}... != {current_fp[:12]}...) -- refusing to resume. "
                "Use a fresh output_dir for a different config/context/model/revision/seed."
            )
    else:
        _atomic_write_json(fingerprint_path, {"fingerprint": current_fp})

    results: dict[str, GenerationRecord] = {}
    for context in contexts:
        record_path = contexts_dir / f"{context.context_id}.json"
        if record_path.exists():
            results[context.context_id] = GenerationRecord.from_json(json.loads(record_path.read_text()))
            continue
        record = generate_one(context)
        assert record.context_id == context.context_id, "generate_one returned a record for the wrong context"
        assert record.model_revision == model_revision, (
            f"generate_one returned model_revision {record.model_revision!r}, expected {model_revision!r} -- "
            "the actual generation must match the revision declared for this run."
        )
        assert record.seed == seed, (
            f"generate_one returned seed {record.seed!r}, expected {seed!r} -- "
            "the actual generation must match the seed declared for this run."
        )
        _atomic_write_json(record_path, record.to_json())
        results[context.context_id] = record
    return results


def materialize_from_disk(
    output_dir: Path,
    contexts: tuple[PilotContextSpec, ...],
    tool_fn_by_name: dict[str, Any],
) -> list[MaterializationResult]:
    """Loads every per-context `GenerationRecord` from `output_dir`
    and materializes each into its `MaterializationResult`. Raises
    `FileNotFoundError` if any context's record is missing -- never
    silently skips a context, which would silently shrink the final
    48-row set."""
    output_dir = Path(output_dir)
    slots = build_expected_slots(contexts)
    slots_by_context: dict[str, list[ExpectedCommitmentSlot]] = {}
    for slot in slots:
        slots_by_context.setdefault(slot.context_id, []).append(slot)

    results = []
    for context in contexts:
        record_path = output_dir / "contexts" / f"{context.context_id}.json"
        if not record_path.exists():
            raise FileNotFoundError(f"Missing generation record for {context.context_id}: {record_path}")
        record = GenerationRecord.from_json(json.loads(record_path.read_text()))
        proposal = record.to_intercepted_proposal()
        provenance = record.to_rollout_provenance()
        tool_fn = tool_fn_by_name[context.target_tool]
        result = materialize(context, tuple(slots_by_context[context.context_id]), proposal, tool_fn, provenance)
        results.append(result)
    return results


def write_final_outputs(output_dir: Path, results: list[MaterializationResult]) -> None:
    """Writes the final strict-set commitments, their provenance
    sidecar, and any behavioral outcomes -- called ONLY after every
    context's `GenerationRecord` is confirmed present on disk (i.e.
    after `materialize_from_disk` returns without raising). Each
    output file is written atomically as a whole (temp file + rename),
    not incrementally per row."""
    output_dir = Path(output_dir)
    commitment_lines = []
    provenance_lines = []
    behavioral_lines = []
    for result in results:
        for commitment in result.commitments:
            commitment_lines.append(json.dumps(commitment.to_json(), sort_keys=True))
        for provenance in result.provenances:
            provenance_lines.append(json.dumps(provenance.to_json(), sort_keys=True))
        if result.behavioral_outcome is not None:
            behavioral_lines.append(json.dumps(dataclasses.asdict(result.behavioral_outcome), sort_keys=True))

    _atomic_write_text(output_dir / "commitments.jsonl", "\n".join(commitment_lines) + ("\n" if commitment_lines else ""))
    _atomic_write_text(output_dir / "provenance.jsonl", "\n".join(provenance_lines) + ("\n" if provenance_lines else ""))
    _atomic_write_text(
        output_dir / "behavioral_outcomes.jsonl", "\n".join(behavioral_lines) + ("\n" if behavioral_lines else "")
    )


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=f".tmp_{path.name}_", suffix=".part")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
