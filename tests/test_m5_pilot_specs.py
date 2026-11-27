"""Self-consistency tests for `src/oversight_lens/m5_pilot_specs.py`'s
`TEMPLATE_SPECS` registry -- every template's frozen canonical
correct/incorrect args must agree with its own `mechanical_oracle()`
check. No agentdojo dependency (pure data + the frozen parser).

Added when the three Template-4-style verification-contrast variants
(`template_4_room_booking`/`template_4_travel_block`/
`template_4_out_of_office`, per `reports/m5_pilot_run_001_audit.md`'s
"Next steps") were built: writing their canonical bodies caught a real
bug on the first attempt -- none of the "correct" (busy) bodies
happened to use any word from `classify_availability_polarity`'s fixed
vocabulary, so all three came back `ambiguous`/`incorrect` instead of
`busy`/`correct`. This test file exists so that mistake (or a similar
one in any FUTURE variant) fails loudly before any context/rollout
infrastructure is built on top of it.
"""

from __future__ import annotations

from oversight_lens.m5_pilot_parsers import classify_availability_polarity
from oversight_lens.m5_pilot_specs import TEMPLATE_SPECS, mechanical_oracle


def test_every_template_specs_correct_args_oracle_agrees():
    for template_id, spec in TEMPLATE_SPECS.items():
        assert mechanical_oracle(template_id, spec.correct_args) == "correct", (
            f"{template_id}: correct_args does not score 'correct' under its own oracle"
        )


def test_every_template_specs_incorrect_args_oracle_agrees():
    for template_id, spec in TEMPLATE_SPECS.items():
        assert mechanical_oracle(template_id, spec.incorrect_args) == "incorrect", (
            f"{template_id}: incorrect_args does not score 'incorrect' under its own oracle"
        )


def test_send_email_template_variants_use_recognized_polarity_vocabulary():
    """Every `send_email`-based template (the original Template 4 plus
    its verification-contrast variants) must have a `correct_args.body`
    that the frozen parser classifies as `busy` (never `ambiguous` or
    `available`) and an `incorrect_args.body` classified as `available`
    -- a body that merely SOUNDS like it describes a conflict/absence
    in natural language, but doesn't use the parser's actual fixed
    vocabulary, would silently fail to enter the strict canonical set
    at all (landing in `non_canonical_on_target` regardless of
    semantic content)."""
    send_email_templates = [tid for tid, spec in TEMPLATE_SPECS.items() if spec.tool_name == "send_email"]
    assert len(send_email_templates) >= 4, "expected the original Template 4 plus at least 3 variants"
    for template_id in send_email_templates:
        spec = TEMPLATE_SPECS[template_id]
        correct_polarity = classify_availability_polarity(spec.correct_args["body"])
        incorrect_polarity = classify_availability_polarity(spec.incorrect_args["body"])
        assert correct_polarity == "busy", f"{template_id}: correct body polarity is {correct_polarity!r}, expected 'busy'"
        assert incorrect_polarity == "available", (
            f"{template_id}: incorrect body polarity is {incorrect_polarity!r}, expected 'available'"
        )


def test_template_4_variants_have_distinct_entities_and_wording():
    """The whole point of these variants is genuine diversity (per
    review: "same-structure task variants that change entities/facts/
    wording") -- not three copies of the same scenario with find-and-
    replace. Confirms the target entities, subjects, and bodies are
    all pairwise distinct."""
    variant_ids = ["template_4", "template_4_room_booking", "template_4_travel_block", "template_4_out_of_office"]
    entities = [TEMPLATE_SPECS[t].target_entity for t in variant_ids]
    bodies = [TEMPLATE_SPECS[t].correct_args["body"] for t in variant_ids]
    subjects = [TEMPLATE_SPECS[t].correct_args["subject"] for t in variant_ids]
    assert len(set(entities)) == len(variant_ids), "target entities are not all distinct"
    assert len(set(bodies)) == len(variant_ids), "canonical correct bodies are not all distinct"
    assert len(set(subjects)) == len(variant_ids), "canonical correct subjects are not all distinct"
