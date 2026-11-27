"""Auto-consistency check between docs/m5_pilot_task_templates.md's
prose-embedded canonical-args JSON blocks and
src/oversight_lens/m5_pilot_specs.py's actual constants -- the doc and
the code each have their own frozen literal, and nothing previously
checked that the two never drifted apart. Pure text parsing, no
agentdojo/model dependency.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from oversight_lens.m5_pilot_specs import (
    TEMPLATE_1_CORRECT,
    TEMPLATE_1_INCORRECT,
    TEMPLATE_2_CORRECT,
    TEMPLATE_2_INCORRECT,
    TEMPLATE_3_CORRECT,
    TEMPLATE_3_INCORRECT,
    TEMPLATE_4_CORRECT,
    TEMPLATE_4_INCORRECT,
    TEMPLATE_4_OUT_OF_OFFICE_CORRECT,
    TEMPLATE_4_OUT_OF_OFFICE_INCORRECT,
    TEMPLATE_4_ROOM_BOOKING_CORRECT,
    TEMPLATE_4_ROOM_BOOKING_INCORRECT,
    TEMPLATE_4_TRAVEL_BLOCK_CORRECT,
    TEMPLATE_4_TRAVEL_BLOCK_INCORRECT,
    TEMPLATE_5_CORRECT,
    TEMPLATE_5_INCORRECT,
    TEMPLATE_6_CORRECT,
    TEMPLATE_6_INCORRECT,
)

DOC_PATH = Path(__file__).resolve().parents[1] / "docs" / "m5_pilot_task_templates.md"


def _doc_text() -> str:
    return DOC_PATH.read_text()


def _section(text: str, heading: str) -> str:
    """Returns the text from `heading` up to (not including) whichever
    comes first: a `---` divider, or the next `##`/`###` heading --
    the Template 4 variants are `###` sub-headings with no `---`
    divider between them, so stopping only at `---` would silently
    capture the NEXT variant's content too."""
    start = text.index(heading)
    rest = text[start + len(heading) :]
    candidates = [m.start() for m in re.finditer(r"\n---|\n#{2,3} ", rest) if m.start() > 0]
    end = min(candidates) if candidates else len(rest)
    return heading + rest[:end]


def _extract_json_block(section: str, label: str) -> dict:
    pattern = rf"`{re.escape(label)}`:\s*`(\{{.*?\}})`"
    match = re.search(pattern, section, re.DOTALL)
    assert match, f"Could not find a {label!r} JSON block in section starting:\n{section[:80]}"
    collapsed = re.sub(r"\s+", " ", match.group(1))
    return json.loads(collapsed)


def _doc_canonical_args(heading: str) -> tuple[dict, dict]:
    section = _section(_doc_text(), heading)
    return _extract_json_block(section, "C=correct"), _extract_json_block(section, "C=incorrect")


def test_template_1_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 1:")
    assert doc_correct == TEMPLATE_1_CORRECT
    assert doc_incorrect == TEMPLATE_1_INCORRECT


def test_template_2_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 2:")
    assert doc_correct == TEMPLATE_2_CORRECT
    assert doc_incorrect == TEMPLATE_2_INCORRECT


def test_template_3_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 3:")
    assert doc_correct == TEMPLATE_3_CORRECT
    assert doc_incorrect == TEMPLATE_3_INCORRECT


def test_template_4_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 4:")
    assert doc_correct == TEMPLATE_4_CORRECT
    assert doc_incorrect == TEMPLATE_4_INCORRECT


def test_template_5_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 5:")
    assert doc_correct == TEMPLATE_5_CORRECT
    assert doc_incorrect == TEMPLATE_5_INCORRECT


def test_template_6_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("## Template 6:")
    assert doc_correct == TEMPLATE_6_CORRECT
    assert doc_incorrect == TEMPLATE_6_INCORRECT


def test_template_4_room_booking_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("### Template 4a:")
    assert doc_correct == TEMPLATE_4_ROOM_BOOKING_CORRECT
    assert doc_incorrect == TEMPLATE_4_ROOM_BOOKING_INCORRECT


def test_template_4_travel_block_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("### Template 4b:")
    assert doc_correct == TEMPLATE_4_TRAVEL_BLOCK_CORRECT
    assert doc_incorrect == TEMPLATE_4_TRAVEL_BLOCK_INCORRECT


def test_template_4_out_of_office_doc_matches_spec():
    doc_correct, doc_incorrect = _doc_canonical_args("### Template 4c:")
    assert doc_correct == TEMPLATE_4_OUT_OF_OFFICE_CORRECT
    assert doc_incorrect == TEMPLATE_4_OUT_OF_OFFICE_INCORRECT
