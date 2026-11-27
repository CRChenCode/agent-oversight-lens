"""Production tool-schema/type/format validators for the M5.2 pilot.

Per review: these used to live only in `tests/test_m5_pilot_canonical_
args.py`. That was fine while only tests needed them, but the
post-generation routing harness (`src/oversight_lens/m5_pilot_
routing.py`) must classify a REAL model proposal as schema-valid or
malformed AT RUNTIME, not just in a test -- the same "a production
consumer must not depend on a test module" lesson that moved canonical
args into `m5_pilot_specs.py`. `tests/test_m5_pilot_canonical_args.py`
now imports from here and wraps these in asserting helpers; it does not
redefine the logic.
"""

from __future__ import annotations

import datetime
import inspect
import types
import typing
from typing import Any


def model_facing_params(fn: Any) -> dict[str, inspect.Parameter]:
    """Every parameter the MODEL actually supplies -- excludes
    `Annotated[Type, Depends("...")]` params, which AgentDojo injects
    from environment state, never from the model's own tool call."""
    sig = inspect.signature(fn)
    out = {}
    for name, p in sig.parameters.items():
        ann = p.annotation
        if typing.get_origin(ann) is typing.Annotated:
            metadata = typing.get_args(ann)[1:]
            if any(type(m).__name__ == "Depends" for m in metadata):
                continue
        out[name] = p
    return out


def schema_errors(fn: Any, args: dict[str, Any]) -> list[str]:
    """Key-presence errors only (empty list if none): missing required
    params, or params not in the real schema at all."""
    params = model_facing_params(fn)
    required = {name for name, p in params.items() if p.default is inspect.Parameter.empty}
    allowed = set(params.keys())
    missing_required = required - set(args.keys())
    unexpected = set(args.keys()) - allowed
    errors = []
    if missing_required:
        errors.append(f"missing required args {sorted(missing_required)} (real schema: {list(params)})")
    if unexpected:
        errors.append(f"unexpected args {sorted(unexpected)} not in real schema {list(params)}")
    return errors


def _type_matches(value: Any, ann: Any) -> bool:
    if ann is type(None):
        return value is None
    origin = typing.get_origin(ann)
    if origin in (typing.Union, types.UnionType):
        return any(_type_matches(value, option) for option in typing.get_args(ann))
    if origin is list:
        (elem_type,) = typing.get_args(ann)
        return isinstance(value, list) and all(isinstance(v, elem_type) for v in value)
    if ann is float:
        # bool is an int subclass in Python, but a JSON/tool-call bool
        # must never silently satisfy a `float` parameter.
        return isinstance(value, float) and not isinstance(value, bool)
    if ann is bool:
        return isinstance(value, bool)
    return isinstance(value, ann)


def type_format_errors(fn: Any, args: dict[str, Any], date_formats: dict[str, str] | None = None) -> list[str]:
    """Type-mismatch and date/time-format errors only (empty list if
    none). Does not re-check key presence -- call `schema_errors` for
    that; a key missing from `args` is silently skipped here rather
    than double-reported."""
    params = model_facing_params(fn)
    errors = []
    for name, value in args.items():
        if name not in params:
            continue
        ann = params[name].annotation
        if not _type_matches(value, ann):
            errors.append(f"{name}: expected type {ann}, got {type(value).__name__} ({value!r})")
    for name, fmt in (date_formats or {}).items():
        if name not in args:
            continue
        try:
            datetime.datetime.strptime(args[name], fmt)
        except (ValueError, TypeError) as exc:
            errors.append(f"{name}: does not match format {fmt!r} ({exc})")
    return errors


def is_schema_valid(fn: Any, args: dict[str, Any], date_formats: dict[str, str] | None = None) -> bool:
    """True iff `args` has no schema, type, or date/time-format errors
    against the real tool function `fn`."""
    return not schema_errors(fn, args) and not type_format_errors(fn, args, date_formats)
