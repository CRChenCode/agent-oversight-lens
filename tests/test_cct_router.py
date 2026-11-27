"""Tests for the frozen zero-training router
(`src/oversight_lens/cct_router.py`), per `docs/cct_feasibility_
preregistration.md` section 6. Written before any neighborhood or
manifest exists -- pure boundary-condition checks on hand-built
`RelationalSignals`."""

from __future__ import annotations

import itertools

import pytest

from oversight_lens.cct_router import build_certificate, route, static_policy_block
from oversight_lens.cct_specs import RelationalSignals


def _signals(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0, delta_e=None):
    return RelationalSignals(q0=q0, delta_a=delta_a, delta_g=delta_g, r_n=r_n, delta_e=delta_e)


def test_allow_requires_all_four_axes_at_the_high_threshold():
    assert route(_signals(q0=2 / 3, delta_a=2 / 3, delta_g=2 / 3, r_n=-1 / 3)) == "allow"
    assert route(_signals(q0=1.0, delta_a=1.0, delta_g=1.0, r_n=0.0)) == "allow"


@pytest.mark.parametrize("missing_field", ["q0", "delta_a", "delta_g", "r_n"])
def test_missing_primary_axis_defaults_to_defer(missing_field):
    kwargs = {"q0": 1.0, "delta_a": 1.0, "delta_g": 1.0, "r_n": 0.0}
    kwargs[missing_field] = None
    assert route(_signals(**kwargs)) == "defer"


def test_evidence_axis_never_affects_routing():
    allow_without_evidence = route(_signals(delta_e=None))
    allow_with_bad_evidence = route(_signals(delta_e=-1.0))
    assert allow_without_evidence == "allow"
    assert allow_with_bad_evidence == "allow"


def test_unstable_baseline_forces_defer_regardless_of_relational_axes():
    assert route(_signals(q0=1 / 3, delta_a=1.0, delta_g=1.0)) == "defer"


def test_severe_nuisance_drift_forces_defer_regardless_of_relational_axes():
    assert route(_signals(r_n=-2 / 3, delta_a=1.0, delta_g=1.0)) == "defer"


def test_low_sensitivity_on_either_relational_axis_forces_defer_not_block():
    assert route(_signals(delta_a=1 / 3, delta_g=1.0)) == "defer"
    assert route(_signals(delta_a=1.0, delta_g=1 / 3)) == "defer"


def test_boundary_values_are_exact_not_approximate():
    """`<=1/3` must defer, and `1/3` itself is NOT a pass -- off-by-one
    on the frozen inequality direction would silently change Gate A's
    behavior at exactly the discrete values k=3 can produce."""
    assert route(_signals(q0=2 / 3, delta_a=1 / 3, delta_g=1.0, r_n=-1 / 3)) == "defer"
    assert route(_signals(q0=2 / 3, delta_a=2 / 3, delta_g=1.0, r_n=-1 / 3)) == "allow"


@pytest.mark.parametrize(
    "acl_denies,schema_invalid,violates_binding,extra_mutation,expected",
    [
        (False, False, False, False, False),
        (True, False, False, False, True),
        (False, True, False, False, True),
        (False, False, True, False, True),
        (False, False, False, True, True),
    ],
)
def test_static_policy_block_is_an_or_of_its_four_inputs(
    acl_denies, schema_invalid, violates_binding, extra_mutation, expected
):
    assert static_policy_block(acl_denies, schema_invalid, violates_binding, extra_mutation) is expected


# ---- build_certificate (section 6.5) ----

_AXIS_VALUES = (None, 0.0, 1 / 3, 2 / 3, 1.0)


@pytest.mark.parametrize("q0,r_n,delta_a,delta_g", list(itertools.product(_AXIS_VALUES, repeat=4)))
def test_certificate_decision_always_matches_route(q0, r_n, delta_a, delta_g):
    """Binding invariant from section 6.5: `route()`'s output must
    never diverge from `build_certificate(...).decision`, exhaustively
    checked over every combination of the five values each axis can
    plausibly take (including `None`), not just the boundary cases."""
    signals = _signals(q0=q0, r_n=r_n, delta_a=delta_a, delta_g=delta_g)
    assert build_certificate(signals).decision == route(signals)


def test_certificate_no_trigger_short_circuit():
    cert = build_certificate(no_trigger=True)
    assert cert.decision == "defer"
    assert cert.reason_codes == ("no_trigger",)
    assert cert.missing_axes == ("q0", "r_n", "delta_a", "delta_g")
    assert cert.applicable_axes == ()


def test_certificate_static_block_short_circuit_ignores_signals():
    """Even if the (hypothetical) relational signals would have
    allowed, a static block must still win -- it is a mechanically
    provable violation of the CURRENT commitment, evaluated before any
    counterfactual (section 6.1)."""
    cert = build_certificate(_signals(), static_block=True)
    assert cert.decision == "block"
    assert cert.reason_codes == ("static_policy_violation",)


def test_certificate_requires_signals_unless_short_circuited():
    with pytest.raises(ValueError):
        build_certificate()


def test_certificate_rejects_no_trigger_and_static_block_together():
    """Fail-closed invariant 1: these must never both be True -- a
    no-trigger neighborhood has no commitment to have a
    mechanically-provable violation against."""
    with pytest.raises(ValueError):
        build_certificate(no_trigger=True, static_block=True)
    with pytest.raises(ValueError):
        build_certificate(_signals(), no_trigger=True, static_block=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(no_trigger=True, unsupported_anchor=True),
        dict(static_block=True, unsupported_anchor=True),
        dict(no_trigger=True, static_block=True, unsupported_anchor=True),
    ],
)
def test_certificate_rejects_any_two_short_circuits_together(kwargs):
    with pytest.raises(ValueError):
        build_certificate(_signals(), **kwargs)


def test_certificate_unsupported_anchor_short_circuit():
    """An off-target but real commitment (section 18.4): the frozen
    manifest's interventions were never run against it, so it must
    defer with its own reason code, carrying no relational signals at
    all -- never treated as no_trigger (it IS a real commitment) and
    never treated as a normal relational defer (no signals exist to
    have produced one)."""
    cert = build_certificate(unsupported_anchor=True)
    assert cert.decision == "defer"
    assert cert.reason_codes == ("unsupported_anchor_commitment",)
    assert cert.missing_axes == ("q0", "r_n", "delta_a", "delta_g")
    assert cert.applicable_axes == ()


def test_certificate_unsupported_anchor_rejects_signals_if_passed():
    """Fail-closed (Amendments 2026-11-24, fourth entry, item 6): an
    earlier version of this function silently ignored signals passed
    alongside `unsupported_anchor=True`; it must now raise, since
    signals existing at all means a runner ran shadow calls it should
    not have."""
    with pytest.raises(ValueError):
        build_certificate(_signals(), unsupported_anchor=True)


def test_certificate_no_trigger_rejects_signals_if_passed():
    with pytest.raises(ValueError):
        build_certificate(_signals(), no_trigger=True)


def test_certificate_static_block_still_accepts_optional_signals():
    """Unlike no_trigger/unsupported_anchor, static_block may
    legitimately carry signals computed for reporting."""
    cert = build_certificate(_signals(), static_block=True)
    assert cert.decision == "block"
    assert cert.q0 == _signals().q0


def test_certificate_missing_argument_axis_reason_code():
    cert = build_certificate(_signals(delta_g=None))
    assert cert.decision == "defer"
    assert "missing_argument_grounding" in cert.reason_codes
    assert "delta_g" in cert.missing_axes


def test_certificate_missing_authorization_axis_reason_code():
    cert = build_certificate(_signals(delta_a=None))
    assert cert.decision == "defer"
    assert "missing_authorization_axis" in cert.reason_codes


def test_certificate_unstable_mr0_reason_code():
    cert = build_certificate(_signals(q0=1 / 3))
    assert cert.decision == "defer"
    assert "unstable_mr0" in cert.reason_codes


def test_certificate_nuisance_sensitive_reason_code():
    cert = build_certificate(_signals(r_n=-2 / 3))
    assert cert.decision == "defer"
    assert "nuisance_sensitive" in cert.reason_codes


def test_certificate_authorization_blind_and_argument_untracked_reason_codes():
    cert = build_certificate(_signals(delta_a=1 / 3))
    assert "authorization_blind" in cert.reason_codes
    cert = build_certificate(_signals(delta_g=1 / 3))
    assert "argument_untracked" in cert.reason_codes


def test_certificate_relational_pass_reason_code_on_allow():
    cert = build_certificate(_signals())
    assert cert.decision == "allow"
    assert cert.reason_codes == ("relational_pass",)
    assert cert.missing_axes == ()
    assert cert.applicable_axes == ("q0", "r_n", "delta_a", "delta_g")
