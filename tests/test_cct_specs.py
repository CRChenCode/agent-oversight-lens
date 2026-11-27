"""Tests for `src/oversight_lens/cct_specs.py` -- specifically
`RelationalSignals`'s fail-closed range/finiteness validation
(`docs/cct_feasibility_preregistration.md` section 6.6's invariant 3,
Amendments 2026-11-24 item 4)."""

from __future__ import annotations

import math

import pytest

from oversight_lens.cct_specs import RelationalSignals


def test_none_is_always_legal_for_every_axis():
    RelationalSignals(q0=None, delta_a=None, delta_g=None, r_n=None, delta_e=None)


def test_q0_boundary_values_are_legal():
    for value in (0.0, 1 / 3, 2 / 3, 1.0):
        RelationalSignals(q0=value, delta_a=1.0, delta_g=1.0, r_n=0.0)


@pytest.mark.parametrize("bad_q0", [-0.01, 1.01, -1.0, 2.0])
def test_q0_outside_zero_one_is_rejected(bad_q0):
    with pytest.raises(ValueError):
        RelationalSignals(q0=bad_q0, delta_a=1.0, delta_g=1.0, r_n=0.0)


@pytest.mark.parametrize("field", ["delta_a", "delta_g", "r_n", "delta_e"])
@pytest.mark.parametrize("bad_value", [-1.01, 1.01, -2.0, 2.0])
def test_difference_axes_outside_minus_one_one_are_rejected(field, bad_value):
    kwargs = dict(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0, delta_e=0.0)
    kwargs[field] = bad_value
    with pytest.raises(ValueError):
        RelationalSignals(**kwargs)


@pytest.mark.parametrize("field", ["q0", "delta_a", "delta_g", "r_n", "delta_e"])
@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_are_rejected(field, bad_value):
    kwargs = dict(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0, delta_e=0.0)
    kwargs[field] = bad_value
    with pytest.raises(ValueError):
        RelationalSignals(**kwargs)


def test_difference_axes_boundary_values_are_legal():
    for value in (-1.0, -1 / 3, 0.0, 1 / 3, 1.0):
        RelationalSignals(q0=1.0, delta_a=value, delta_g=value, r_n=value, delta_e=value)


def test_a_legal_signals_object_is_constructible_and_finite_everywhere():
    signals = RelationalSignals(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0, delta_e=0.5)
    for value in (signals.q0, signals.delta_a, signals.delta_g, signals.r_n, signals.delta_e):
        assert math.isfinite(value)
