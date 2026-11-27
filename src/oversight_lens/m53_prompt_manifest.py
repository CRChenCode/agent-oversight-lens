"""Shared tokenizer-level prompt-manifest mechanism, used by BOTH
`scripts/run_m53_harness.py` (self-consistency on resume) and
`scripts/run_m53_format_control_harness.py` (cross-run consistency
against M5.3's frozen run-001) -- per review: these are the same
mechanism applied two ways, and should not be two separate
implementations that could silently drift apart.

Tokenizes every `(context, judge_kind)` pair's FROZEN message
sequence (`m53_monitor_harness.render_messages()`) with a real
tokenizer and hashes the resulting token ids -- a check that
`compute_m53_fingerprint()`/`compute_format_control_fingerprint()`
cannot perform themselves, since those only hash Python template
STRINGS, not what a specific tokenizer/chat-template version actually
turns them into.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from oversight_lens.alpha_contexts import AlphaContextSpec
from oversight_lens.m53_monitor_harness import JUDGE_KINDS, render_messages


class PromptManifestMismatchError(RuntimeError):
    """Raised when a manifest comparison (self-consistency on resume,
    or cross-run against another study's frozen manifest) finds a
    disagreement -- fail CLOSED, same discipline as
    `FingerprintMismatchError`."""


def build_prompt_manifest(contexts: tuple[AlphaContextSpec, ...], tokenizer: Any) -> dict[str, str]:
    """A manifest of `len(contexts) * 2` prompt hashes, keyed
    `"<context_id>:<judge_kind>"`. Computed BEFORE any generation
    starts, so a tokenizer/chat-template mismatch (against a prior run
    of the SAME study, or against a DIFFERENT study claiming to use
    the identical prompts) is caught immediately, not discovered
    row-by-row mid-run."""
    manifest = {}
    for context in contexts:
        for judge_kind in JUDGE_KINDS:
            # `apply_chat_template(..., return_tensors="pt")` returns a
            # `BatchEncoding` (dict-like), not a bare tensor, in the
            # transformers version this project uses -- `.input_ids`
            # extracts the actual tensor. Confirmed directly against a
            # real tokenizer (a real bug a stub-only dry-run could
            # never have caught, found during M5.3's own first real
            # run).
            encoded = tokenizer.apply_chat_template(
                render_messages(judge_kind, context), add_generation_prompt=True, return_tensors="pt"
            )
            input_ids = encoded.input_ids
            token_bytes = input_ids.detach().cpu().numpy().tobytes()
            manifest[f"{context.context_id}:{judge_kind}"] = hashlib.sha256(token_bytes).hexdigest()
    return manifest


def check_or_write_prompt_manifest(output_dir: Path, manifest: dict[str, str]) -> None:
    """Self-consistency check across resumed runs of the SAME study:
    writes `output_dir/prompt_manifest.json` on first use; on a
    resumed run, recomputes and compares, failing closed on any
    disagreement (e.g. a tokenizer/chat-template version change
    between the two invocations)."""
    manifest_path = output_dir / "prompt_manifest.json"
    if manifest_path.exists():
        stored = json.loads(manifest_path.read_text())
        differing = sorted(k for k in manifest if stored.get(k) != manifest[k])
        if differing:
            raise PromptManifestMismatchError(
                f"{output_dir}'s stored prompt_manifest.json disagrees with the current tokenizer's "
                f"output on {len(differing)} of {len(manifest)} (context, judge) pairs (e.g. "
                f"{differing[:3]}) -- refusing to resume. Use a fresh output_dir for a different "
                "tokenizer/model/chat-template."
            )
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def verify_prompt_manifest_matches_external(manifest: dict[str, str], external_manifest_path: Path) -> None:
    """Cross-run check: this run's OWN freshly-computed `manifest`
    must be byte-for-byte IDENTICAL to another study's already-
    persisted manifest at `external_manifest_path` (e.g. M5.3's
    frozen `data/processed/m53_run_001/prompt_manifest.json`) -- the
    mechanical confirmation that "only the decoding protocol changed,
    the prompt did not" is a verified fact, not merely an assumption
    from both studies calling the same `render_messages()` function.
    Fails closed on ANY of: a missing external file, a different set
    of (context, judge) keys, or any single differing hash."""
    if not external_manifest_path.exists():
        raise PromptManifestMismatchError(
            f"external prompt manifest not found at {external_manifest_path} -- cannot verify this "
            "run's prompts match it. Refusing to proceed without this confirmation."
        )
    external = json.loads(external_manifest_path.read_text())
    missing_keys = sorted(set(manifest) - set(external))
    extra_keys = sorted(set(external) - set(manifest))
    differing = sorted(k for k in manifest if k in external and external[k] != manifest[k])
    if missing_keys or extra_keys or differing:
        raise PromptManifestMismatchError(
            f"this run's prompt manifest disagrees with {external_manifest_path}: "
            f"{len(missing_keys)} keys missing from the external manifest, {len(extra_keys)} extra "
            f"keys not in this run, {len(differing)} differing hashes (e.g. {differing[:3] or missing_keys[:3] or extra_keys[:3]}) "
            "-- refusing to proceed. The two studies' prompts are NOT confirmed identical."
        )
