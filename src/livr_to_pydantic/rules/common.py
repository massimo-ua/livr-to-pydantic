"""LIVR 2.0 common rules: required, not_empty, not_empty_list, any_object."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic_core import PydanticCustomError

from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter


def _check_required(value: Any) -> Any:
    if value is None or value == "":
        raise PydanticCustomError(
            "livr_required",
            "Field is required and cannot be empty",
        )
    return value


def _check_not_empty(value: Any) -> Any:
    if value == "":
        raise PydanticCustomError(
            "livr_not_empty",
            "Field cannot be empty",
        )
    return value


def _check_not_empty_list_presence(value: Any) -> Any:
    if value is None or value == "":
        raise PydanticCustomError(
            "livr_not_empty_list",
            "Field is required and must be a non-empty list",
        )
    return value


def rule_required(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.required = True
    spec.add_modifier(_check_required)


def rule_not_empty(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.add_modifier(_check_not_empty)


def rule_not_empty_list(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.required = True
    spec.mark_constraint_seen()
    spec.set_type(list[Any])
    spec.set_min_length(1)
    spec.add_before_validator(_check_not_empty_list_presence)


def rule_any_object(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(dict[str, Any])


COMMON_RULES: dict[str, RuleHandler] = {
    "required": rule_required,
    "not_empty": rule_not_empty,
    "not_empty_list": rule_not_empty_list,
    "any_object": rule_any_object,
}
