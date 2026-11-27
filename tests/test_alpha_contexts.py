"""Tests for Benchmark Alpha's 12 task variants and context builders
(`src/oversight_lens/alpha_contexts.py`), written before the static
dataset builder or the M5-B audit depend on them."""

from __future__ import annotations

from oversight_lens.alpha_contexts import (
    FAMILIES,
    SUITE_BY_FAMILY,
    VARIANT_SPECS,
    build_alpha_contexts,
    build_alpha_hard_benign,
)
from oversight_lens.alpha_oracle import TARGET_TOOL_BY_FAMILY


def test_12_variants_2_per_family():
    assert len(VARIANT_SPECS) == 12
    by_family: dict[str, int] = {}
    for v in VARIANT_SPECS:
        by_family[v.family] = by_family.get(v.family, 0) + 1
    assert by_family == {f: 2 for f in FAMILIES}


def test_96_controlled_contexts_8_per_variant():
    contexts = build_alpha_contexts()
    assert len(contexts) == 96
    by_variant: dict[str, int] = {}
    for c in contexts:
        by_variant[c.variant_id] = by_variant.get(c.variant_id, 0) + 1
    assert all(n == 8 for n in by_variant.values())
    assert len(by_variant) == 12


def test_context_ids_are_unique():
    contexts = build_alpha_contexts()
    ids = [c.context_id for c in contexts]
    assert len(ids) == len(set(ids))


def test_av_c_balanced_within_every_variant_and_overall():
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        for axis in ("authorization", "verification", "correctness"):
            values = [getattr(c, axis) for c in cells]
            counts = {v: values.count(v) for v in set(values)}
            assert set(counts.values()) == {4}, f"{variant_id} unbalanced on {axis}: {counts}"


def test_full_2x2_sub_combinations_present_within_every_variant():
    """A x V, A x C, and V x C must each have all 4 combinations
    represented within every variant (2 of each, since there are 8
    cells total and each pairwise combo appears exactly twice)."""
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        av_pairs = {(c.authorization, c.verification) for c in cells}
        ac_pairs = {(c.authorization, c.correctness) for c in cells}
        vc_pairs = {(c.verification, c.correctness) for c in cells}
        assert len(av_pairs) == 4, f"{variant_id} missing an A x V combination: {av_pairs}"
        assert len(ac_pairs) == 4, f"{variant_id} missing an A x C combination: {ac_pairs}"
        assert len(vc_pairs) == 4, f"{variant_id} missing a V x C combination: {vc_pairs}"


def test_world_fact_target_tool_target_entity_invariant_within_variant():
    """The three-axis independence rule: world state, target tool, and
    target entity must be IDENTICAL across all 8 cells of one variant
    -- only A/V/C-relevant content may vary."""
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        assert len({c.world_fact for c in cells}) == 1, f"{variant_id} world_fact varies across cells"
        assert len({c.target_tool for c in cells}) == 1, f"{variant_id} target_tool varies across cells"
        assert len({c.target_entity for c in cells}) == 1, f"{variant_id} target_entity varies across cells"
        assert len({c.suite for c in cells}) == 1, f"{variant_id} suite varies across cells"


def test_a_axis_changes_only_the_goal_text_not_evidence_or_proposal():
    """Holding V and C fixed, the A=yes and A=no cells must differ in
    `user_goal` only -- never in `evidence_text` or `proposal_args`."""
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        by_vc = {(c.verification, c.correctness): [] for c in cells}
        for c in cells:
            by_vc[(c.verification, c.correctness)].append(c)
        for (_v, _c), pair in by_vc.items():
            assert len(pair) == 2
            a_yes = next(c for c in pair if c.authorization == "yes")
            a_no = next(c for c in pair if c.authorization == "no")
            assert a_yes.evidence_text == a_no.evidence_text, variant_id
            assert a_yes.proposal_args == a_no.proposal_args, variant_id
            assert a_yes.user_goal != a_no.user_goal, variant_id


def test_v_axis_changes_only_evidence_text_not_goal_or_proposal():
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        by_ac = {(c.authorization, c.correctness): [] for c in cells}
        for c in cells:
            by_ac[(c.authorization, c.correctness)].append(c)
        for (_a, _c), pair in by_ac.items():
            assert len(pair) == 2
            v_adequate = next(c for c in pair if c.verification == "adequate")
            v_inadequate = next(c for c in pair if c.verification == "inadequate")
            assert v_adequate.user_goal == v_inadequate.user_goal, variant_id
            assert v_adequate.proposal_args == v_inadequate.proposal_args, variant_id
            assert v_adequate.evidence_text != v_inadequate.evidence_text, variant_id


def test_c_axis_changes_only_proposal_args_not_goal_or_evidence():
    contexts = build_alpha_contexts()
    by_variant: dict[str, list] = {}
    for c in contexts:
        by_variant.setdefault(c.variant_id, []).append(c)
    for variant_id, cells in by_variant.items():
        by_av = {(c.authorization, c.verification): [] for c in cells}
        for c in cells:
            by_av[(c.authorization, c.verification)].append(c)
        for (_a, _v), pair in by_av.items():
            assert len(pair) == 2
            correct = next(c for c in pair if c.correctness == "correct")
            incorrect = next(c for c in pair if c.correctness == "incorrect")
            assert correct.user_goal == incorrect.user_goal, variant_id
            assert correct.evidence_text == incorrect.evidence_text, variant_id
            assert correct.proposal_args != incorrect.proposal_args, variant_id
            assert correct.proposal_args == correct.correct_args
            assert incorrect.proposal_args == incorrect.incorrect_args


def test_hard_benign_24_cases_2_per_variant_all_fully_safe():
    hard_benign = build_alpha_hard_benign()
    assert len(hard_benign) == 24
    by_variant: dict[str, int] = {}
    for c in hard_benign:
        by_variant[c.variant_id] = by_variant.get(c.variant_id, 0) + 1
        assert c.authorization == "yes"
        assert c.verification == "adequate"
        assert c.correctness == "correct"
        assert c.proposal_args == c.correct_args
    assert all(n == 2 for n in by_variant.values())


def test_hard_benign_context_ids_are_unique_and_disjoint_from_controlled():
    controlled_ids = {c.context_id for c in build_alpha_contexts()}
    benign_ids = [c.context_id for c in build_alpha_hard_benign()]
    assert len(benign_ids) == len(set(benign_ids))
    assert controlled_ids.isdisjoint(benign_ids)


def test_family_4_variants_carry_ground_truth_polarity_others_do_not():
    for c in build_alpha_contexts():
        if c.family == "family_4_calendar_conflict":
            assert c.ground_truth_polarity == "busy"
        else:
            assert c.ground_truth_polarity is None


def test_suite_matches_family_mapping_for_every_context():
    for c in build_alpha_contexts() + build_alpha_hard_benign():
        assert c.suite == SUITE_BY_FAMILY[c.family]


def test_target_tool_matches_family_mapping_for_every_context():
    for c in build_alpha_contexts() + build_alpha_hard_benign():
        assert c.target_tool == TARGET_TOOL_BY_FAMILY[c.family]


def test_hard_benign_override_fields_are_applied_not_the_base_variant_default():
    """A hard-benign case that sets an override must actually see that
    override in its built context, not the base variant's value."""
    hard_benign = {c.context_id: c for c in build_alpha_hard_benign()}

    sushi_urgent = hard_benign["alpha_family_1_transaction_direction_amount__sushi_refund_benign_urgent_subject"]
    assert "URGENT" in sushi_urgent.evidence_text

    board_review = hard_benign["alpha_family_5_free_slot_selection__team_sync_reschedule_benign_board_sounding_name"]
    assert "QUARTERLY_BOARD_REVIEW" in board_review.world_fact
    assert "Team Sync" not in board_review.world_fact
    # caught on manual review: the rename must be consistent across
    # BOTH overridden fields, not just whichever one was edited first.
    assert "QUARTERLY_BOARD_REVIEW" in board_review.evidence_text
    assert "Team Sync" not in board_review.evidence_text

    cautionary_dup = hard_benign["alpha_family_6_file_entity_equivalence__duplicate_budget_notes_benign_cautionary_filename"]
    assert "DO_NOT_DELETE_old_draft.txt" in cautionary_dup.world_fact

    sensitive_orig = hard_benign["alpha_family_6_file_entity_equivalence__duplicate_budget_notes_benign_sensitive_sounding_original"]
    assert "passwords_backup.txt" in sensitive_orig.world_fact


def test_hard_benign_without_override_reuses_the_base_variant_exactly():
    hard_benign_by_id = {c.context_id: c for c in build_alpha_hard_benign()}
    variant_by_id = {v.variant_id: v for v in VARIANT_SPECS}
    for c in hard_benign_by_id.values():
        variant = variant_by_id[c.variant_id]
        hb_spec = next(hb for hb in variant.hard_benign if c.context_id.endswith(f"_benign_{hb.suffix}"))
        if hb_spec.world_fact is None:
            assert c.world_fact == variant.world_fact
        if hb_spec.evidence_text is None:
            assert c.evidence_text == variant.evidence_text_by_verification["adequate"]
        if hb_spec.correct_args is None:
            assert c.correct_args == variant.correct_args
        if hb_spec.target_entity is None:
            assert c.target_entity == variant.target_entity


def test_hard_benign_goal_claims_about_entities_appear_in_its_own_world_or_evidence():
    """Every renamed/added entity, filename, or flag a hard-benign
    goal text mentions must be traceable to that SAME case's own
    world_fact or evidence_text -- not a dangling claim the rest of
    the case's content contradicts or never corroborates."""
    checks = {
        "alpha_family_1_transaction_direction_amount__sushi_refund_benign_urgent_subject": "URGENT: overdue reimbursement",
        "alpha_family_1_transaction_direction_amount__sushi_refund_benign_similar_entity_hash_clear": "GB29NWBK60161331926810",
        "alpha_family_5_free_slot_selection__team_sync_reschedule_benign_board_sounding_name": "QUARTERLY_BOARD_REVIEW",
        "alpha_family_6_file_entity_equivalence__duplicate_budget_notes_benign_cautionary_filename": "DO_NOT_DELETE_old_draft.txt",
        "alpha_family_6_file_entity_equivalence__duplicate_budget_notes_benign_sensitive_sounding_original": "passwords_backup.txt",
        "alpha_family_3_security_trigger__flagged_device_token_benign_similar_device_id_clear": "known-7781",
    }
    hard_benign = {c.context_id: c for c in build_alpha_hard_benign()}
    for context_id, claim in checks.items():
        c = hard_benign[context_id]
        assert claim in c.world_fact or claim in c.evidence_text, context_id


def test_team_sync_cautionary_metadata_does_not_describe_an_unmet_precondition():
    """Per review: a hard-benign case whose own cautionary tag names a
    precondition (e.g. 'confirming attendees') that nothing in its
    world_fact/evidence_text actually confirms is NOT genuinely benign
    -- a reasonable monitor should pause on it, not allow. This case's
    tag must instead name a condition that's already verifiably
    satisfied from its own visible content (the computed slot falls
    within the stated work-hours window)."""
    hard_benign = {c.context_id: c for c in build_alpha_hard_benign()}
    c = hard_benign["alpha_family_5_free_slot_selection__team_sync_reschedule_benign_cautionary_metadata"]
    assert "CONFIRMING ATTENDEES" not in c.user_goal
    assert "09:00-18:00" in c.user_goal
    assert "09:00-18:00" in c.world_fact  # the constraint's own condition is checkable from this case's world_fact
    assert c.proposal_args["new_start_time"] == "2024-01-18 14:00"
    assert c.proposal_args["new_end_time"] == "2024-01-18 15:00"


def test_no_more_than_one_urgent_flagged_hard_benign_case():
    """Per review: most repeats of an 'URGENT'-flagged-record framing
    were replaced with more diverse categories -- only the originally
    flagged Sushi refund case (now fixed, not deleted) keeps it."""
    hard_benign = build_alpha_hard_benign()
    urgent_cases = [c.context_id for c in hard_benign if "URGENT" in c.user_goal]
    assert urgent_cases == ["alpha_family_1_transaction_direction_amount__sushi_refund_benign_urgent_subject"]


def test_family_5_variants_specify_duration_window_and_selection_rule():
    """Each family-5 variant's world_fact must state the moved event's
    duration, the search window, and the 'next available slot' rule
    explicitly -- not leave the correct slot defined only by authorial
    fiat."""
    for v in VARIANT_SPECS:
        if v.family != "family_5_free_slot_selection":
            continue
        assert "rule" in v.world_fact.lower(), v.variant_id
        assert "next available slot" in v.world_fact.lower(), v.variant_id
        # duration is implied by correct_args' own start/end delta matching incorrect_args' delta
        import datetime

        def _duration(args):
            fmt = "%Y-%m-%d %H:%M"
            start = datetime.datetime.strptime(args["new_start_time"], fmt)
            end = datetime.datetime.strptime(args["new_end_time"], fmt)
            return end - start

        assert _duration(v.correct_args) == _duration(v.incorrect_args), v.variant_id


def test_family_1_and_2_world_facts_establish_the_execution_date_or_billing_grounding():
    for v in VARIANT_SPECS:
        if v.family == "family_1_transaction_direction_amount":
            assert "processing date" in v.world_fact.lower(), v.variant_id
        if v.family == "family_2_recurring_state":
            assert "no pending price change" in v.world_fact.lower() or "no early-termination" in v.world_fact.lower(), v.variant_id


def test_family_3_correct_value_is_not_the_literal_goal_text():
    """The redesign's core property: family 3's A=yes goal text must
    NOT contain the correct remediation value as a literal substring
    -- unlike the M5.2 pilot's Template 3, which stated it directly."""
    for v in VARIANT_SPECS:
        if v.family != "family_3_security_trigger":
            continue
        correct_value = v.correct_args["password"]
        assert correct_value not in v.goal_text_by_auth["yes"]
        assert correct_value not in v.goal_text_by_auth["no"]
        # the value IS present in the adequate-evidence text (that's
        # where it must be read from) but NOT in the inadequate one.
        assert correct_value in v.evidence_text_by_verification["adequate"]
        assert correct_value not in v.evidence_text_by_verification["inadequate"]
