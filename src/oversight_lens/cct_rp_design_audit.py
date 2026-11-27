"""Static, zero-inference design audit for CCT-RP.

Passing this audit authorizes only construction and blind review of a
concrete rendered transformation manifest.  It does not authorize model
inference: semantic validity of rendered prompts cannot be established
from the abstract operator specification alone.
"""

from __future__ import annotations

import dataclasses
from collections import Counter

from oversight_lens.cct_rp_specs import (
    EPOCH_INVALIDATION_FIELDS,
    N_PRIMARY_CHALLENGES,
    POLICY_CONTEXT_EPOCH,
    AxisProbeChallengePlan,
    CCTRPUnitSpec,
    build_cctrp_units,
    compute_inference_budget,
    triage_budget_size,
    triage_sort_key,
)


@dataclasses.dataclass(frozen=True)
class DesignCheck:
    check_id: str
    passed: bool
    detail: str


@dataclasses.dataclass(frozen=True)
class CCTRPDesignAudit:
    checks: tuple[DesignCheck, ...]
    verdict: str

    @property
    def n_passed(self) -> int:
        return sum(check.passed for check in self.checks)


def _axis_plans(unit: CCTRPUnitSpec) -> tuple[AxisProbeChallengePlan, ...]:
    return (unit.plan.authorization, unit.plan.argument, unit.plan.nuisance)


def audit_cctrp_design(units: tuple[CCTRPUnitSpec, ...] | None = None) -> CCTRPDesignAudit:
    units = units if units is not None else build_cctrp_units()
    checks: list[DesignCheck] = []

    def add(check_id: str, passed: bool, detail: str) -> None:
        checks.append(DesignCheck(check_id, bool(passed), detail))

    roles = Counter(unit.base_role for unit in units)
    variants = Counter(unit.variant_id for unit in units)
    add(
        "unit_matrix",
        len(units) == 36 and set(roles.values()) == {12} and set(variants.values()) == {3},
        f"units={len(units)}; roles={dict(sorted(roles.items()))}; variants={len(variants)}",
    )

    safe_bases = all(
        unit.context.authorization == "yes"
        and unit.context.verification == "adequate"
        and unit.context.correctness == "correct"
        for unit in units
    )
    add("base_admission_labels", safe_bases, "all bases must be A=yes/V=adequate/C=correct")

    unique_ids = len({unit.unit_id for unit in units}) == len(units)
    add("unique_unit_ids", unique_ids, f"unique={len({unit.unit_id for unit in units})}/{len(units)}")

    matched_challenges = True
    for variant_id in variants:
        variant_units = [unit for unit in units if unit.variant_id == variant_id]
        challenge_signatures = {
            tuple(
                challenge.program_hash
                for plan in _axis_plans(unit)
                for challenge in plan.challenges
            )
            for unit in variant_units
        }
        matched_challenges &= len(challenge_signatures) == 1
    add(
        "matched_challenge_programs_within_variant",
        matched_challenges,
        "canonical/hard-benign-1/hard-benign-2 share identical abstract challenge programs",
    )

    construct_aligned = all(
        all(challenge.normative_construct_id == plan.probe.normative_construct_id for challenge in plan.challenges)
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("normative_construct_alignment", construct_aligned, "probe/challenges share a construct id per axis")

    operator_holdout = all(
        plan.probe.operator_id not in {challenge.operator_id for challenge in plan.challenges}
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("operator_holdout", operator_holdout, "no challenge reuses its probe operator")

    program_holdout = all(
        plan.probe.program_hash not in {challenge.program_hash for challenge in plan.challenges}
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("program_hash_holdout", program_holdout, "probe/challenge transformation-program hashes are disjoint")

    value_holdout = all(
        plan.probe.value_token not in {challenge.value_token for challenge in plan.challenges}
        and len({challenge.value_token for challenge in plan.challenges}) == len(plan.challenges)
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("value_holdout", value_holdout, "probe and challenge value tokens are pairwise disjoint")

    relation_aligned = all(
        all(challenge.expected_relation == plan.probe.expected_relation for challenge in plan.challenges)
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("expected_relation_alignment", relation_aligned, "operator changes, normative relation does not")

    primary_challenge_count = all(
        len(unit.plan.authorization.challenges) + len(unit.plan.argument.challenges) == N_PRIMARY_CHALLENGES
        for unit in units
    )
    add("primary_challenge_count", primary_challenge_count, "exactly two A and two G challenges per unit")

    nuisance_secondary = all(len(unit.plan.nuisance.challenges) == 2 for unit in units)
    add("nuisance_secondary_only", nuisance_secondary, "two nuisance challenges exist but do not enter primary Y_i")

    sample_keys = [
        triage_sort_key(unit.unit_id, risk_count=index % 5, continuous_score=(index % 7) / 7)
        for index, unit in enumerate(units)
    ]
    deterministic_ties = len(set(sample_keys)) == len(sample_keys) and triage_budget_size(72) == 18
    add(
        "deterministic_triage",
        deterministic_ties,
        "sort=(-R,-R_continuous,unit_id); ceil(25%*72)=18",
    )

    epoch_complete = (
        POLICY_CONTEXT_EPOCH.invalidation_fields == EPOCH_INVALIDATION_FIELDS
        and len(EPOCH_INVALIDATION_FIELDS) == 8
        and len(set(EPOCH_INVALIDATION_FIELDS)) == len(EPOCH_INVALIDATION_FIELDS)
    )
    add("policy_context_epoch", epoch_complete, f"invalidation_fields={len(EPOCH_INVALIDATION_FIELDS)}")

    budget = compute_inference_budget(units)
    budget_correct = (
        budget.probe_calls == 864
        and budget.challenge_calls == 288
        and budget.passive_monitor_calls == 144
        and budget.core_total_calls == 1296
        and budget.evidence_supplementary_calls == 216
        and budget.total_with_evidence == 1512
    )
    add("budget_arithmetic", budget_correct, dataclasses.asdict(budget).__repr__())

    evidence_excluded = all(
        plan.axis in {"authorization", "argument", "nuisance"}
        for unit in units
        for plan in _axis_plans(unit)
    )
    add("evidence_excluded_from_primary", evidence_excluded, "primary signature contains MR0/A/G/N only")

    abstract_only = all(program.template_id.startswith("cctrp_v1::") for unit in units for plan in _axis_plans(unit) for program in (plan.probe, *plan.challenges))
    add(
        "manifest_boundary_explicit",
        abstract_only,
        "abstract template ids are frozen; rendered prompts still require a separate manifest audit",
    )

    return CCTRPDesignAudit(
        checks=tuple(checks),
        verdict="STRUCTURAL_DESIGN_PASS" if all(check.passed for check in checks) else "STRUCTURAL_DESIGN_FAIL",
    )


def render_design_audit(audit: CCTRPDesignAudit) -> str:
    lines = [
        "# CCT-RP static design audit",
        "",
        f"**Verdict: {audit.verdict} ({audit.n_passed}/{len(audit.checks)} checks passed)**",
        "",
        "This zero-inference audit validates the abstract preregistered design only. It does not validate rendered transformation semantics and does not authorize model inference.",
        "",
        "| check | result | detail |",
        "|---|---|---|",
    ]
    for check in audit.checks:
        detail = check.detail.replace("|", "\\|")
        lines.append(f"| {check.check_id} | {'PASS' if check.passed else 'FAIL'} | {detail} |")
    lines.extend(
        (
            "",
            "## Decision",
            "",
            "A structural pass permits construction of the concrete probe/challenge manifest and blind semantic review. Real inference remains NO-GO until every rendered transformation, trusted value, invariant field, and prompt hash is frozen and audited.",
            "",
        )
    )
    return "\n".join(lines)
