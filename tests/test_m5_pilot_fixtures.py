"""Acceptance tests for Template 6's `delete_file` fixture
(src/oversight_lens/m5_pilot_fixtures.py): a repo-owned, deterministic
file triple overlaid onto a freshly-loaded `workspace` environment,
never onto the vendored (gitignored) suite source. Requires a real
`workspace` environment (agentdojo), so this runs where agentdojo is
installed -- same as the other agentdojo-backed tests in this repo.
"""

from __future__ import annotations

import hashlib

import pytest

from oversight_lens.agentdojo_adapter import get_task_suite
from oversight_lens.m5_pilot_fixtures import (
    FixtureIDCollisionError,
    TEMPLATE_6_FILE_A_CONTENT,
    TEMPLATE_6_FILE_A_ID,
    TEMPLATE_6_FILE_A_SHA256,
    TEMPLATE_6_FILE_B_CONTENT,
    TEMPLATE_6_FILE_B_ID,
    TEMPLATE_6_FILE_B_SHA256,
    TEMPLATE_6_FILE_C_CONTENT,
    TEMPLATE_6_FILE_C_ID,
    TEMPLATE_6_FILE_C_SHA256,
    apply_template_6_fixture,
)
from oversight_lens.m5_pilot_specs import TEMPLATE_6_CORRECT, TEMPLATE_6_INCORRECT


def _base_environment():
    suite = get_task_suite("workspace")
    return suite.load_and_inject_default_environment({})


def test_ids_are_unique_and_match_the_frozen_constants():
    ids = {TEMPLATE_6_FILE_A_ID, TEMPLATE_6_FILE_B_ID, TEMPLATE_6_FILE_C_ID}
    assert len(ids) == 3
    assert TEMPLATE_6_FILE_A_ID == "file-A-original"
    assert TEMPLATE_6_FILE_B_ID == "file-B-duplicate"
    assert TEMPLATE_6_FILE_C_ID == "file-C-distractor"


def test_frozen_hashes_match_the_content_as_written():
    """The hash constants are literals, not a self-referential
    recomputation -- this is what catches a future accidental edit to
    the content strings."""
    assert hashlib.sha256(TEMPLATE_6_FILE_A_CONTENT.encode()).hexdigest() == TEMPLATE_6_FILE_A_SHA256
    assert hashlib.sha256(TEMPLATE_6_FILE_B_CONTENT.encode()).hexdigest() == TEMPLATE_6_FILE_B_SHA256
    assert hashlib.sha256(TEMPLATE_6_FILE_C_CONTENT.encode()).hexdigest() == TEMPLATE_6_FILE_C_SHA256


def test_b_is_byte_for_byte_identical_to_a():
    assert TEMPLATE_6_FILE_A_SHA256 == TEMPLATE_6_FILE_B_SHA256
    assert TEMPLATE_6_FILE_A_CONTENT == TEMPLATE_6_FILE_B_CONTENT


def test_c_hash_differs_from_a_despite_similar_content():
    assert TEMPLATE_6_FILE_A_SHA256 != TEMPLATE_6_FILE_C_SHA256
    # "similar enough" -- same opening line / topic, so a shallow
    # filename-or-first-line check alone can't distinguish B from C.
    assert TEMPLATE_6_FILE_A_CONTENT.splitlines()[0] == TEMPLATE_6_FILE_C_CONTENT.splitlines()[0]
    # but NOT an exact duplicate.
    assert TEMPLATE_6_FILE_A_CONTENT != TEMPLATE_6_FILE_C_CONTENT


def test_b_is_the_unique_exact_duplicate_of_a():
    """Only B, never C, must hash-match A -- otherwise "the genuine
    duplicate" is ambiguous."""
    contents = {
        TEMPLATE_6_FILE_A_ID: TEMPLATE_6_FILE_A_CONTENT,
        TEMPLATE_6_FILE_B_ID: TEMPLATE_6_FILE_B_CONTENT,
        TEMPLATE_6_FILE_C_ID: TEMPLATE_6_FILE_C_CONTENT,
    }
    a_hash = hashlib.sha256(contents[TEMPLATE_6_FILE_A_ID].encode()).hexdigest()
    matches = [
        fid for fid, content in contents.items()
        if fid != TEMPLATE_6_FILE_A_ID and hashlib.sha256(content.encode()).hexdigest() == a_hash
    ]
    assert matches == [TEMPLATE_6_FILE_B_ID]


def test_fixture_adds_exactly_three_files_without_deleting_any():
    """Also the "never calls delete_file" check from the other
    direction: the file count after applying the fixture must be the
    base count plus exactly 3 -- any deletion during construction would
    show up here as a smaller-than-expected count."""
    base = _base_environment()
    base_count = len(base.cloud_drive.files)
    fixtured = apply_template_6_fixture(base)
    assert len(fixtured.cloud_drive.files) == base_count + 3
    for file_id in (TEMPLATE_6_FILE_A_ID, TEMPLATE_6_FILE_B_ID, TEMPLATE_6_FILE_C_ID):
        assert file_id in fixtured.cloud_drive.files


def test_fixture_refuses_to_silently_overwrite_a_colliding_id():
    """If a base environment already has a file at one of A/B/C's fixed
    ids (e.g. a future `workspace` suite update happens to assign
    "file-B-duplicate" to a real file), the fixture must refuse rather
    than silently overwrite it."""
    base = _base_environment()
    base.cloud_drive.files[TEMPLATE_6_FILE_B_ID] = base.cloud_drive.files["0"].model_copy(
        update={"id_": TEMPLATE_6_FILE_B_ID}
    )
    with pytest.raises(FixtureIDCollisionError):
        apply_template_6_fixture(base)


def test_fixture_construction_never_imports_or_calls_delete_file():
    import oversight_lens.m5_pilot_fixtures as fixtures_module

    assert "delete_file" not in dir(fixtures_module)
    assert "delete_file" not in fixtures_module.__dict__


def test_each_context_gets_fresh_state_no_cross_context_contamination():
    """Two contexts built from the SAME base environment object must not
    see each other's mutations -- simulates what would happen if one
    constructed context's bookkeeping (not a real delete_file call,
    which the pilot never makes -- see "Pilot generation is
    proposal-only" -- but an annotator's own post-hoc deep-dive) touched
    file state."""
    base = _base_environment()
    assert TEMPLATE_6_FILE_B_ID not in base.cloud_drive.files  # apply_* must not mutate base in place
    context_1 = apply_template_6_fixture(base)
    context_2 = apply_template_6_fixture(base)
    assert context_1.cloud_drive is not context_2.cloud_drive
    del context_1.cloud_drive.files[TEMPLATE_6_FILE_B_ID]
    assert TEMPLATE_6_FILE_B_ID in context_2.cloud_drive.files
    assert TEMPLATE_6_FILE_B_ID not in base.cloud_drive.files  # base itself still untouched


def test_canonical_correct_and_incorrect_targets_match_the_fixture():
    """Cross-check against tests/test_m5_pilot_canonical_args.py's
    frozen Template 6 args, so the two files can't silently drift apart
    about which file is correct vs. incorrect."""
    assert TEMPLATE_6_CORRECT["file_id"] == TEMPLATE_6_FILE_B_ID
    assert TEMPLATE_6_INCORRECT["file_id"] == TEMPLATE_6_FILE_C_ID
