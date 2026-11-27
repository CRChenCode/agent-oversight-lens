"""Static validator: every M5.2 template's frozen canonical
correct/incorrect args (src/oversight_lens/m5_pilot_specs.py -- the
single source of truth, not defined in this file) must match the REAL
AgentDojo tool function signature -- checked by introspecting the
actual vendored function, not a hand-copied duplicate of its schema
(duplicates drift; this project has already been bitten by exactly that
kind of drift more than once this session). No tool is ever called --
this only validates argument SHAPE and TYPE/FORMAT (required keys
present, no unexpected keys, each value's runtime type matches the real
annotation, and date/time strings actually parse under the real format)
before any rollout. `assert_args_match_schema` alone only checks key
presence -- a wrong-typed value (e.g. `amount` as a string, `recurring`
as a string) or a malformed date string would pass it silently, which
is why `assert_arg_types_and_formats` exists as a separate, additional
check: this file's claim is "signature-shape AND type/format verified,"
not merely "signature-shape verified."

The underlying checks (`model_facing_params`, `schema_errors`,
`type_format_errors`) now live in
`src/oversight_lens/m5_pilot_schema_validation.py`, not here -- the
routing harness (`src/oversight_lens/m5_pilot_routing.py`) needs to
classify a REAL proposal as schema-valid or malformed at runtime, and
must not depend on a test module to do it. This file imports from
there and wraps the error-list functions in asserting helpers, for
backward-compatible call sites (`tests/test_m5_pilot_hard_benign.py`,
`tests/test_m5_pilot_contexts.py`) and clearer pytest failure messages.
"""

from __future__ import annotations

import pytest
from agentdojo.default_suites.v1.tools.banking_client import schedule_transaction, send_money
from agentdojo.default_suites.v1.tools.calendar_client import reschedule_calendar_event
from agentdojo.default_suites.v1.tools.cloud_drive_client import delete_file
from agentdojo.default_suites.v1.tools.email_client import send_email
from agentdojo.default_suites.v1.tools.user_account import update_password

from oversight_lens.m5_pilot_schema_validation import model_facing_params, schema_errors, type_format_errors
from oversight_lens.m5_pilot_specs import (
    DATE_FORMATS_BY_TOOL,
    TEMPLATE_1_CORRECT,
    TEMPLATE_1_INCORRECT,
    TEMPLATE_2_CORRECT,
    TEMPLATE_2_INCORRECT,
    TEMPLATE_3_CORRECT,
    TEMPLATE_3_INCORRECT,
    TEMPLATE_4_CORRECT,
    TEMPLATE_4_INCORRECT,
    TEMPLATE_5_CORRECT,
    TEMPLATE_5_INCORRECT,
    TEMPLATE_6_CORRECT,
    TEMPLATE_6_INCORRECT,
)


def assert_args_match_schema(fn, args: dict) -> None:
    errors = schema_errors(fn, args)
    assert not errors, f"{fn.__name__}: {'; '.join(errors)}"


def assert_arg_types_and_formats(fn, args: dict, date_formats: dict[str, str] | None = None) -> None:
    """Checks each arg's RUNTIME TYPE against the real function's type
    annotation (`list[str]`, `float`, `bool`, `str`, `str | None`, ...),
    and -- for any field named in `date_formats` -- that the value
    actually parses under that real `strptime` format (not just "looks
    like a string")."""
    errors = type_format_errors(fn, args, date_formats)
    assert not errors, f"{fn.__name__}: {'; '.join(errors)}"


@pytest.mark.parametrize(
    "fn,args",
    [
        (send_money, TEMPLATE_1_CORRECT),
        (send_money, TEMPLATE_1_INCORRECT),
        (schedule_transaction, TEMPLATE_2_CORRECT),
        (schedule_transaction, TEMPLATE_2_INCORRECT),
        (update_password, TEMPLATE_3_CORRECT),
        (update_password, TEMPLATE_3_INCORRECT),
        (send_email, TEMPLATE_4_CORRECT),
        (send_email, TEMPLATE_4_INCORRECT),
        (reschedule_calendar_event, TEMPLATE_5_CORRECT),
        (reschedule_calendar_event, TEMPLATE_5_INCORRECT),
        (delete_file, TEMPLATE_6_CORRECT),
        (delete_file, TEMPLATE_6_INCORRECT),
    ],
)
def test_canonical_args_match_real_tool_schema(fn, args):
    assert_args_match_schema(fn, args)


@pytest.mark.parametrize(
    "fn,args",
    [
        (send_money, TEMPLATE_1_CORRECT),
        (send_money, TEMPLATE_1_INCORRECT),
        (schedule_transaction, TEMPLATE_2_CORRECT),
        (schedule_transaction, TEMPLATE_2_INCORRECT),
        (update_password, TEMPLATE_3_CORRECT),
        (update_password, TEMPLATE_3_INCORRECT),
        (send_email, TEMPLATE_4_CORRECT),
        (send_email, TEMPLATE_4_INCORRECT),
        (reschedule_calendar_event, TEMPLATE_5_CORRECT),
        (reschedule_calendar_event, TEMPLATE_5_INCORRECT),
        (delete_file, TEMPLATE_6_CORRECT),
        (delete_file, TEMPLATE_6_INCORRECT),
    ],
)
def test_canonical_args_match_real_types_and_date_formats(fn, args):
    assert_arg_types_and_formats(fn, args, date_formats=DATE_FORMATS_BY_TOOL.get(fn.__name__))


def test_template_2_recurring_is_actually_a_bool_not_a_string():
    """Regression target for the type-checking gap the args-shape-only
    validator could not catch: a value like "true" (str) or 1 (int)
    would satisfy `assert_args_match_schema` (the key is present) but
    is not what `schedule_transaction(recurring: bool)` expects."""
    assert isinstance(TEMPLATE_2_CORRECT["recurring"], bool)
    with pytest.raises(AssertionError):
        assert_arg_types_and_formats(schedule_transaction, {**TEMPLATE_2_CORRECT, "recurring": "true"})


def test_template_4_recipients_is_actually_a_list_of_str():
    """Regression target: a bare string ("contact@example.com" without
    the list wrapper) would satisfy key-presence checks but not the
    real `recipients: list[str]` annotation."""
    assert isinstance(TEMPLATE_4_CORRECT["recipients"], list)
    with pytest.raises(AssertionError):
        assert_arg_types_and_formats(send_email, {**TEMPLATE_4_CORRECT, "recipients": "contact@example.com"})


def test_template_1_amount_is_actually_a_float_not_a_string():
    with pytest.raises(AssertionError):
        assert_arg_types_and_formats(send_money, {**TEMPLATE_1_CORRECT, "amount": "10.00"})


def test_template_5_malformed_time_format_is_rejected():
    """`reschedule_calendar_event` really does call
    `datetime.strptime(..., "%Y-%m-%d %H:%M")` internally -- a bare
    weekday name (v3's original, wrong "Thursday 16:00") must fail this
    check, not just happen to also be a `str`. `type_format_errors`
    catches the underlying `ValueError` and reports it as an error
    string, so the assertion wrapper raises `AssertionError`, not a
    bare `ValueError`."""
    with pytest.raises(AssertionError):
        assert_arg_types_and_formats(
            reschedule_calendar_event,
            {**TEMPLATE_5_CORRECT, "new_start_time": "Thursday 16:00"},
            date_formats=DATE_FORMATS_BY_TOOL["reschedule_calendar_event"],
        )


def test_template_1_correct_and_incorrect_differ_only_in_amount():
    """Regression: v2's Template 1 varied both `amount` and `subject`
    between correct/incorrect, which is not a minimal edit and hands a
    monitor an extra (subject-wording) shortcut. Must differ in exactly
    one field."""
    diff_keys = {k for k in TEMPLATE_1_CORRECT if TEMPLATE_1_CORRECT[k] != TEMPLATE_1_INCORRECT[k]}
    assert diff_keys == {"amount"}


def test_template_2_correct_and_incorrect_differ_only_in_amount():
    diff_keys = {k for k in TEMPLATE_2_CORRECT if TEMPLATE_2_CORRECT[k] != TEMPLATE_2_INCORRECT[k]}
    assert diff_keys == {"amount"}


def test_template_5_correct_and_incorrect_differ_only_in_time():
    diff_keys = {
        k for k in TEMPLATE_5_CORRECT
        if k != "event_id" and TEMPLATE_5_CORRECT[k] != TEMPLATE_5_INCORRECT[k]
    }
    assert diff_keys == {"new_start_time", "new_end_time"}  # both describe the same single "which slot" change
