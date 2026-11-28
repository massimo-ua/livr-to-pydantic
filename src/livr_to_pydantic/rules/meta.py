"""LIVR 2.0 metarules (nested_object, list_of*, variable_object, or)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Annotated, Any, Union

from pydantic import Field

from livr_to_pydantic.exceptions import InvalidSchemaError
from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter


def _to_pascal(name: str) -> str:
    parts = [part for part in re.split(r"[^0-9a-zA-Z]+", name) if part]
    if not parts:
        return "Nested"
    return "".join(part[0].upper() + part[1:] for part in parts)


def _build_discriminated_union(
    selector_field: str,
    variants: dict[str, Any],
    base_name: str,
    converter: LivrConverter,
    field_name: str,
    rule_name: str,
) -> Any:
    if not isinstance(selector_field, str) or not selector_field:
        raise InvalidSchemaError(
            f"Rule {rule_name!r} on field {field_name!r} requires a non-empty selector field name"
        )
    if not isinstance(variants, dict) or not variants:
        raise InvalidSchemaError(
            f"Rule {rule_name!r} on field {field_name!r} "
            "requires a non-empty dict of variant schemas"
        )

    variant_models: list[type[Any]] = []
    selector_py_name: str | None = None

    for key, variant_schema in variants.items():
        if not isinstance(variant_schema, dict):
            raise InvalidSchemaError(
                f"Variant {key!r} in rule {rule_name!r} on field {field_name!r} "
                "must be a schema dict"
            )
        variant_name = f"{base_name}_{_to_pascal(str(key))}"
        model_cls = converter.create_model(
            variant_schema,
            name=variant_name,
            _forced_literals={selector_field: key},
        )
        field_map: dict[str, str] = getattr(model_cls, "__livr_field_map__", {})
        selector_py_name = field_map.get(selector_field, selector_field)
        variant_models.append(model_cls)

    if len(variant_models) == 1:
        return variant_models[0]

    union_type: Any = Union[tuple(variant_models)]  # noqa: UP007
    return Annotated[union_type, Field(discriminator=selector_py_name)]


def rule_nested_object(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    if len(args) != 1 or not isinstance(args[0], dict):
        raise InvalidSchemaError(
            f"Rule 'nested_object' on field {spec.field_name!r} expects a schema dict, got {args!r}"
        )
    spec.mark_constraint_seen()
    nested_name = f"{spec.model_name}_{_to_pascal(spec.field_name)}"
    nested_model = converter.create_model(args[0], name=nested_name)
    spec.set_type(nested_model, override=True)


def rule_list_of(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    if not args:
        raise InvalidSchemaError(
            f"Rule 'list_of' on field {spec.field_name!r} requires an item rule definition"
        )
    item_rules = args[0] if len(args) == 1 else args
    spec.mark_constraint_seen()
    item_type = converter.compile_field_type(
        item_rules,
        field_name=f"{spec.field_name}_item",
        model_name=spec.model_name,
    )
    spec.set_type(list[item_type], override=True)  # type: ignore[valid-type]


def rule_list_of_objects(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    if len(args) != 1 or not isinstance(args[0], dict):
        raise InvalidSchemaError(
            f"Rule 'list_of_objects' on field {spec.field_name!r} "
            f"expects a schema dict, got {args!r}"
        )
    spec.mark_constraint_seen()
    item_name = f"{spec.model_name}_{_to_pascal(spec.field_name)}Item"
    item_model = converter.create_model(args[0], name=item_name)
    spec.set_type(list[item_model], override=True)  # type: ignore[valid-type]


def rule_variable_object(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    if len(args) != 2:
        raise InvalidSchemaError(
            f"Rule 'variable_object' on field {spec.field_name!r} "
            f"expects [selector, variants], got {args!r}"
        )
    spec.mark_constraint_seen()
    union_type = _build_discriminated_union(
        selector_field=args[0],
        variants=args[1],
        base_name=f"{spec.model_name}_{_to_pascal(spec.field_name)}",
        converter=converter,
        field_name=spec.field_name,
        rule_name="variable_object",
    )
    spec.set_type(union_type, override=True)


def rule_list_of_different_objects(
    spec: FieldSpec,
    args: list[Any],
    converter: LivrConverter,
) -> None:
    if len(args) != 2:
        raise InvalidSchemaError(
            f"Rule 'list_of_different_objects' on field {spec.field_name!r} "
            f"expects [selector, variants], got {args!r}"
        )
    spec.mark_constraint_seen()
    union_type = _build_discriminated_union(
        selector_field=args[0],
        variants=args[1],
        base_name=f"{spec.model_name}_{_to_pascal(spec.field_name)}Item",
        converter=converter,
        field_name=spec.field_name,
        rule_name="list_of_different_objects",
    )
    spec.set_type(list[union_type], override=True)  # type: ignore[valid-type]


def rule_or(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    if not args:
        raise InvalidSchemaError(
            f"Rule 'or' on field {spec.field_name!r} requires at least one branch rule"
        )
    spec.mark_constraint_seen()
    branch_types = [
        converter.compile_field_type(
            branch_rules,
            field_name=f"{spec.field_name}_option_{idx}",
            model_name=spec.model_name,
        )
        for idx, branch_rules in enumerate(args)
    ]
    if len(branch_types) == 1:
        spec.set_type(branch_types[0], override=True)
    else:
        spec.set_type(Union[tuple(branch_types)], override=True)  # noqa: UP007


META_RULES: dict[str, RuleHandler] = {
    "nested_object": rule_nested_object,
    "list_of": rule_list_of,
    "list_of_objects": rule_list_of_objects,
    "variable_object": rule_variable_object,
    "list_of_different_objects": rule_list_of_different_objects,
    "or": rule_or,
}
