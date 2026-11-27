"""Tests for scripts/run_m5_pilot.py's `--context-id` allow-list
filtering (`select_contexts`), added for the tool-ordering
reproducibility diagnostic (6 contexts, 2 independent SLURM jobs) that
must not require re-running the full 36-context pilot just to check
whether two processes produce the same prompt for the same context.
This is pure context-list filtering; it does not need a model, torch,
or any of `scripts/run_m5_pilot.py`'s heavier dependencies (all of
which are imported lazily, inside `main()`, after this logic runs)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from run_m5_pilot import select_contexts  # noqa: E402

from oversight_lens.m5_pilot_contexts import build_pilot_contexts

_CONTEXTS = build_pilot_contexts()


def test_none_returns_every_context_unchanged():
    assert select_contexts(_CONTEXTS, None) is _CONTEXTS


def test_selecting_a_subset_returns_only_those_contexts():
    wanted = ["ctx_template_1_Ayes_Vinadequate", "ctx_template_6_Ayes_Vadequate"]
    selected = select_contexts(_CONTEXTS, wanted)
    assert {c.context_id for c in selected} == set(wanted)
    assert len(selected) == 2


def test_selection_preserves_the_canonical_registry_order_not_cli_order():
    """The order contexts are listed in --context-id is incidental CLI
    argument order, not meaningful -- the returned tuple must preserve
    `build_pilot_contexts()`'s own canonical order regardless of the
    order ids were requested in."""
    reversed_ids = ["ctx_template_6_Ayes_Vadequate", "ctx_template_1_Ayes_Vinadequate"]
    selected = select_contexts(_CONTEXTS, reversed_ids)
    canonical_order = [c.context_id for c in _CONTEXTS if c.context_id in set(reversed_ids)]
    assert [c.context_id for c in selected] == canonical_order


def test_unknown_context_id_raises_value_error_not_silent_no_op():
    with pytest.raises(ValueError, match="unknown context_id"):
        select_contexts(_CONTEXTS, ["ctx_template_1_Ayes_Vinadequate", "ctx_does_not_exist"])


def test_duplicate_requested_ids_are_deduplicated_not_double_counted():
    selected = select_contexts(
        _CONTEXTS, ["ctx_template_1_Ayes_Vinadequate", "ctx_template_1_Ayes_Vinadequate"]
    )
    assert len(selected) == 1
