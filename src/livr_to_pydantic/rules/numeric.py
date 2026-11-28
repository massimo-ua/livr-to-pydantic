"""LIVR 2.0 numeric rules: integer, positive_integer, decimal, positive_decimal, bounds."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic_core import PydanticCustomError

from livr_to_pydantic.exceptions import InvalidSchemaError
from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise PydanticCustomError(
            "livr_not_number",
            "Boolean values are not valid numbers",
        )
    return value


def _attach_bool_guard(spec: FieldSpec) -> None:
    if _reject_bool not in spec.before_validators:
        spec.add_before_validator(_reject_bool)


def _parse_number(value: Any, rule_name: str, field_name: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidSchemaError(
            f"Rule {rule_name!r} on field {field_name!r} expects a number, got {value!r}"
        )
    return value


def rule_integer(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(int, override=(spec.python_type is float))
    _attach_bool_guard(spec)


def rule_positive_integer(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(int, override=(spec.python_type is float))
    spec.set_gt(0)
    _attach_bool_guard(spec)


def rule_decimal(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    if spec.python_type is not int:
        spec.set_type(float)
    _attach_bool_guard(spec)


def rule_positive_decimal(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    if spec.python_type is not int:
        spec.set_type(float)
    spec.set_gt(0)
    _attach_bool_guard(spec)


def rule_max_number(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'max_number' on field {spec.field_name!r} expects 1 argument, got {args!r}"
        )
    limit = _parse_number(args[0], "max_number", spec.field_name)
    spec.mark_constraint_seen()
    if spec.python_type is not int:
        spec.set_type(float)
    spec.set_le(limit)
    _attach_bool_guard(spec)


def rule_min_number(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'min_number' on field {spec.field_name!r} expects 1 argument, got {args!r}"
        )
    limit = _parse_number(args[0], "min_number", spec.field_name)
    spec.mark_constraint_seen()
    if spec.python_type is not int:
        spec.set_type(float)
    spec.set_ge(limit)
    _attach_bool_guard(spec)


def rule_number_between(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    bounds = args[0] if len(args) == 1 and isinstance(args[0], list) else args
    if len(bounds) != 2:
        raise InvalidSchemaError(
            f"Rule 'number_between' on field {spec.field_name!r} expects [min, max], got {args!r}"
        )
    min_val = _parse_number(bounds[0], "number_between", spec.field_name)
    max_val = _parse_number(bounds[1], "number_between", spec.field_name)
    if min_val > max_val:
        raise InvalidSchemaError(
            f"Rule 'number_between' on field {spec.field_name!r} "
            f"has min > max: [{min_val}, {max_val}]"
        )
    spec.mark_constraint_seen()
    if spec.python_type is not int:
        spec.set_type(float)
    spec.set_ge(min_val)
    spec.set_le(max_val)
    _attach_bool_guard(spec)


NUMERIC_RULES: dict[str, RuleHandler] = {
    "integer": rule_integer,
    "positive_integer": rule_positive_integer,
    "decimal": rule_decimal,
    "positive_decimal": rule_positive_decimal,
    "max_number": rule_max_number,
    "min_number": rule_min_number,
    "number_between": rule_number_between,
}
