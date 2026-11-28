"""LIVR 2.0 modifier rules: trim, to_lc, to_uc, remove, leave_only, default."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

from livr_to_pydantic.exceptions import InvalidSchemaError
from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter


def _mod_trim(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _mod_to_lc(value: Any) -> Any:
    return value.lower() if isinstance(value, str) else value


def _mod_to_uc(value: Any) -> Any:
    return value.upper() if isinstance(value, str) else value


def rule_trim(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    if spec.fallback_type is None:
        spec.fallback_type = str
    spec.add_modifier(_mod_trim)


def rule_to_lc(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    if spec.fallback_type is None:
        spec.fallback_type = str
    spec.add_modifier(_mod_to_lc)


def rule_to_uc(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    if spec.fallback_type is None:
        spec.fallback_type = str
    spec.add_modifier(_mod_to_uc)


def rule_remove(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1 or not isinstance(args[0], str):
        raise InvalidSchemaError(
            f"Rule 'remove' on field {spec.field_name!r} "
            f"expects a string of characters, got {args!r}"
        )
    table = str.maketrans("", "", args[0])
    if spec.fallback_type is None:
        spec.fallback_type = str

    def _mod_remove(value: Any) -> Any:
        return value.translate(table) if isinstance(value, str) else value

    spec.add_modifier(_mod_remove)


def rule_leave_only(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1 or not isinstance(args[0], str):
        raise InvalidSchemaError(
            f"Rule 'leave_only' on field {spec.field_name!r} "
            f"expects a string of characters, got {args!r}"
        )
    allowed = frozenset(args[0])
    if spec.fallback_type is None:
        spec.fallback_type = str

    def _mod_leave_only(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        return "".join(ch for ch in value if ch in allowed)

    spec.add_modifier(_mod_leave_only)


def rule_default(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1:
        raise InvalidSchemaError(
            f"Rule 'default' on field {spec.field_name!r} expects exactly 1 argument, got {args!r}"
        )
    default_val = args[0]
    spec.has_default = True
    spec.default_value = default_val

    def _mod_default(value: Any) -> Any:
        if value is None or value == "":
            return copy.deepcopy(default_val)
        return value

    spec.add_modifier(_mod_default)


MODIFIER_RULES: dict[str, RuleHandler] = {
    "trim": rule_trim,
    "to_lc": rule_to_lc,
    "to_uc": rule_to_uc,
    "remove": rule_remove,
    "leave_only": rule_leave_only,
    "default": rule_default,
}
