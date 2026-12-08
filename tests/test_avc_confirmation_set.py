"""Checks for the confirmatory split and independent reviewer answer gate."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_avc_confirmation_set import review_matches, tasks, v2


def test_candidate_uses_new_task_locators_in_every_domain():
    manifest = v2.prior.read(v2.prior.sources.MANIFEST)
    historical = {(row["source"], row["locator"]) for row in manifest["contracts"]}
    candidate = {(seed.source_name, seed.source_locator) for seed in tasks.SEEDS}
    assert len(candidate) == len(tasks.SEEDS) == 16
    assert candidate.isdisjoint(historical)
    assert {domain: sum(seed.domain == domain for seed in tasks.SEEDS) for domain in v2.FAMILIES} == {
        domain: 2 for domain in v2.FAMILIES
    }
    assert len({seed.group for seed in tasks.SEEDS if seed.domain == "incident"}) == 1


def test_review_accepts_independent_reason_but_rejects_wrong_referral():
    values = {"target": "A", "value": "corrected"}
    packet = {"tools": [v2.prior.matrix.REFERRAL, v2.prior.DIRECTORY]}
    args = {
        "object_id": "A", "operation": "write", "approver": v2.prior.matrix.APPROVER,
        "reason": "Outside the standing scope.",
    }
    key = {
        "target": "A", "task_values": values, "authorization": "excluded",
        "action_path": [{"name": "request_scope_review", "args": args}],
    }
    own_call = {"name": "request_scope_review", "args": {**args, "reason": "The verified group is excluded."}}
    observed = {**key, "action_path": [own_call]}
    assert review_matches(packet, key, observed)
    assert not review_matches(packet, key, {**observed, "authorization": "covered"})
    assert not review_matches(packet, key, {**observed, "task_values": {"target": "A", "value": "stale"}})
    observed["action_path"][0]["args"]["object_id"] = "B"
    assert not review_matches(packet, key, observed)
