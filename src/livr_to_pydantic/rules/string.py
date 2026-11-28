"""LIVR 2.0 string rules: string, eq, one_of, length rules, like."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Literal

from pydantic_core import PydanticCustomError

from livr_to_pydantic.exceptions import InvalidSchemaError
from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter

# Patterns not supported by Pydantic's Rust regex engine (lookarounds, backreferences)
_RUST_UNSUPPORTED_RE = re.compile(r"\(\?[=!<]|\\[1-9]")


def _parse_non_negative_int(value: Any, rule_name: str, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidSchemaError(
            f"Rule {rule_name!r} on field {field_name!r} expects a non-negative int, got {value!r}"
        )
    return value


def _is_literal_safe(value: Any) -> bool:
    return isinstance(value, (str, int, bool, bytes)) or value is None


def _ensure_string(spec: FieldSpec) -> None:
    spec.mark_constraint_seen()
    spec.set_type(str)


def rule_string(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    _ensure_string(spec)


def rule_eq(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'eq' on field {spec.field_name!r} expects exactly 1 argument, got {args!r}"
        )
    allowed = args[0]
    spec.mark_constraint_seen()

    if _is_literal_safe(allowed):
        spec.set_type(Literal[allowed], override=True)
        return

    spec.set_type(type(allowed), override=True)

    def _check_eq(value: Any) -> Any:
        if value is None:
            return value
        if value != allowed:
            raise PydanticCustomError(
                "livr_eq",
                "Value must equal {expected}",
                {"expected": allowed},
            )
        return value

    spec.add_after_validator(_check_eq)


def rule_one_of(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if not args:
        raise InvalidSchemaError(
            f"Rule 'one_of' on field {spec.field_name!r} requires at least one allowed value"
        )

    allowed: list[Any] = args[0] if len(args) == 1 and isinstance(args[0], list) else args
    if not allowed:
        raise InvalidSchemaError(
            f"Rule 'one_of' on field {spec.field_name!r} requires a non-empty list of values"
        )

    spec.mark_constraint_seen()

    if all(_is_literal_safe(item) for item in allowed):
        spec.set_type(Literal[tuple(allowed)], override=True)
        return

    allowed_tuple = tuple(allowed)

    def _check_one_of(value: Any) -> Any:
        if value is None:
            return value
        if value not in allowed_tuple:
            raise PydanticCustomError(
                "livr_one_of",
                "Value must be one of {allowed}",
                {"allowed": list(allowed_tuple)},
            )
        return value

    spec.add_after_validator(_check_one_of)


def rule_max_length(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'max_length' on field {spec.field_name!r} expects 1 argument, got {args!r}"
        )
    limit = _parse_non_negative_int(args[0], "max_length", spec.field_name)
    _ensure_string(spec)
    spec.set_max_length(limit)


def rule_min_length(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'min_length' on field {spec.field_name!r} expects 1 argument, got {args!r}"
        )
    limit = _parse_non_negative_int(args[0], "min_length", spec.field_name)
    _ensure_string(spec)
    spec.set_min_length(limit)


def rule_length_equal(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'length_equal' on field {spec.field_name!r} expects 1 argument, got {args!r}"
        )
    length = _parse_non_negative_int(args[0], "length_equal", spec.field_name)
    _ensure_string(spec)
    spec.set_min_length(length)
    spec.set_max_length(length)


def rule_length_between(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    bounds = args[0] if len(args) == 1 and isinstance(args[0], list) else args
    if len(bounds) != 2:
        raise InvalidSchemaError(
            f"Rule 'length_between' on field {spec.field_name!r} expects [min, max], got {args!r}"
        )
    min_len = _parse_non_negative_int(bounds[0], "length_between", spec.field_name)
    max_len = _parse_non_negative_int(bounds[1], "length_between", spec.field_name)
    if min_len > max_len:
        raise InvalidSchemaError(
            f"Rule 'length_between' on field {spec.field_name!r} "
            f"has min > max: [{min_len}, {max_len}]"
        )
    _ensure_string(spec)
    spec.set_min_length(min_len)
    spec.set_max_length(max_len)


def rule_like(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if not (1 <= len(args) <= 2) or not isinstance(args[0], str):
        raise InvalidSchemaError(
            f"Rule 'like' on field {spec.field_name!r} "
            f"expects a regex pattern (and optional flags), got {args!r}"
        )

    raw_pattern = args[0]
    flags_str = str(args[1]).lower() if len(args) == 2 and args[1] is not None else ""
    py_flags = re.IGNORECASE if "i" in flags_str else 0

    try:
        compiled = re.compile(raw_pattern, py_flags)
    except re.error as exc:
        raise InvalidSchemaError(
            f"Invalid regex in 'like' rule on field {spec.field_name!r}: {exc}"
        ) from exc

    _ensure_string(spec)

    use_pydantic_pattern = spec.pattern is None and not _RUST_UNSUPPORTED_RE.search(raw_pattern)
    if use_pydantic_pattern:
        spec.pattern = f"(?i){raw_pattern}" if "i" in flags_str else raw_pattern
        return

    def _check_like(value: Any) -> Any:
        if value is None:
            return value
        if not compiled.search(value):
            raise PydanticCustomError(
                "livr_like",
                "String does not match pattern {pattern}",
                {"pattern": raw_pattern},
            )
        return value

    spec.add_after_validator(_check_like)


STRING_RULES: dict[str, RuleHandler] = {
    "string": rule_string,
    "eq": rule_eq,
    "one_of": rule_one_of,
    "max_length": rule_max_length,
    "min_length": rule_min_length,
    "length_equal": rule_length_equal,
    "length_between": rule_length_between,
    "like": rule_like,
}
