"""LivrConverter and create_from_livr entry point."""

from __future__ import annotations

import keyword
import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, create_model, model_validator

from livr_to_pydantic.exceptions import InvalidSchemaError, UnknownRuleError
from livr_to_pydantic.parser import ParsedRule, load_livr_schema, parse_field_rules
from livr_to_pydantic.rules import DEFAULT_RULES
from livr_to_pydantic.rules.modifiers import _mod_trim
from livr_to_pydantic.spec import FieldSpec, RuleHandler

AliasInput = Mapping[str, Any] | Sequence[Mapping[str, Any]]

_NON_IDENT_RE = re.compile(r"[^0-9a-zA-Z_]")


def _sanitize_field_name(
    raw_name: str,
    used_names: set[str],
    base_cls: type[BaseModel],
) -> tuple[str, str | None]:
    """Return ``(python_name, alias_or_none)`` for a LIVR field key."""
    is_valid_direct = (
        raw_name.isidentifier()
        and not keyword.iskeyword(raw_name)
        and not raw_name.startswith("_")
        and not hasattr(base_cls, raw_name)
        and raw_name not in used_names
    )
    if is_valid_direct:
        used_names.add(raw_name)
        return raw_name, None

    candidate = _NON_IDENT_RE.sub("_", raw_name).lstrip("_")
    if not candidate or candidate[0].isdigit() or hasattr(base_cls, candidate):
        candidate = f"field_{candidate}" if candidate else "field"

    while keyword.iskeyword(candidate) or hasattr(base_cls, candidate) or candidate in used_names:
        candidate = f"{candidate}_"

    used_names.add(candidate)
    return candidate, raw_name


class LivrConverter:
    """Configurable converter that builds Pydantic v2 models from LIVR schemas.

    Register custom rules or LIVR aliases once on a converter instance and reuse it
    across multiple schemas.
    """

    def __init__(
        self,
        *,
        auto_trim: bool = False,
        base: type[BaseModel] = BaseModel,
        config: ConfigDict | None = None,
        custom_rules: Mapping[str, RuleHandler] | None = None,
        aliases: AliasInput | None = None,
    ) -> None:
        self.auto_trim = auto_trim
        self.base = base
        self.config = dict(config) if config is not None else None
        self._rules: dict[str, RuleHandler] = dict(DEFAULT_RULES)
        self._aliases: dict[str, Any] = {}

        if custom_rules:
            for rule_name, handler in custom_rules.items():
                self.register_rule(rule_name, handler)

        if aliases:
            self._register_aliases_input(aliases)

    def register_rule(self, name: str, handler: RuleHandler) -> None:
        """Register or override a LIVR rule handler on this converter."""
        if not isinstance(name, str) or not name:
            raise InvalidSchemaError("Rule name must be a non-empty string")
        self._aliases.pop(name, None)
        self._rules[name] = handler

    def register_alias(
        self,
        name_or_definition: str | Mapping[str, Any],
        rules: Any = None,
    ) -> None:
        """Register a composite LIVR alias rule.

        Supports both Pythonic and LIVR-native forms:
        - ``converter.register_alias("adult_age", ["required", {"min_number": 18}])``
        - ``converter.register_alias({"name": "adult_age", "rules": [...]})``
        """
        if isinstance(name_or_definition, Mapping):
            alias_name = name_or_definition.get("name")
            alias_rules = name_or_definition.get("rules")
            if not isinstance(alias_name, str) or not alias_name:
                raise InvalidSchemaError("Alias definition must include a non-empty 'name'")
            if alias_rules is None:
                raise InvalidSchemaError(f"Alias {alias_name!r} must include 'rules'")
        else:
            alias_name = name_or_definition
            alias_rules = rules
            if not isinstance(alias_name, str) or not alias_name:
                raise InvalidSchemaError("Alias name must be a non-empty string")
            if alias_rules is None:
                raise InvalidSchemaError(f"Alias {alias_name!r} requires a rules definition")

        # Validate alias syntax eagerly so broken aliases fail fast.
        parse_field_rules(alias_rules, field_name=alias_name)
        self._rules.pop(alias_name, None)
        self._aliases[alias_name] = alias_rules

    def _register_aliases_input(self, aliases: AliasInput) -> None:
        if isinstance(aliases, Mapping):
            for name, rules in aliases.items():
                self.register_alias(name, rules)
        else:
            for definition in aliases:
                self.register_alias(definition)

    def _apply_rules(
        self,
        spec: FieldSpec,
        parsed_rules: list[ParsedRule],
        active_aliases: frozenset[str],
    ) -> None:
        for rule in parsed_rules:
            if rule.name in self._aliases:
                if rule.name in active_aliases:
                    raise InvalidSchemaError(
                        f"Circular LIVR alias reference detected involving {rule.name!r}"
                    )
                expanded = parse_field_rules(self._aliases[rule.name], field_name=spec.field_name)
                self._apply_rules(spec, expanded, active_aliases | {rule.name})
                continue

            handler = self._rules.get(rule.name)
            if handler is None:
                raise UnknownRuleError(rule.name, field_name=spec.field_name)

            handler(spec, rule.args, self)

    def _compile_field_spec(
        self,
        raw_rules: Any,
        *,
        field_name: str,
        python_name: str,
        model_name: str,
        alias: str | None = None,
    ) -> FieldSpec:
        spec = FieldSpec(
            field_name=field_name,
            python_name=python_name,
            model_name=model_name,
            alias=alias,
        )
        if self.auto_trim:
            spec.add_before_validator(_mod_trim)

        parsed = parse_field_rules(raw_rules, field_name=field_name)
        self._apply_rules(spec, parsed, frozenset())
        return spec

    def compile_field_type(
        self,
        raw_rules: Any,
        *,
        field_name: str,
        model_name: str = "LivrModel",
    ) -> Any:
        """Compile a LIVR rule expression into a standalone Pydantic type annotation.

        Used internally by metarules such as ``list_of`` and ``or``.
        """
        spec = self._compile_field_spec(
            raw_rules,
            field_name=field_name,
            python_name=field_name,
            model_name=model_name,
        )
        return spec.to_type_expression(allow_none=False)

    def create_model(
        self,
        schema: dict[str, Any] | str,
        *,
        name: str = "LivrModel",
        base: type[BaseModel] | None = None,
        config: ConfigDict | None = None,
        _forced_literals: dict[str, Any] | None = None,
    ) -> type[BaseModel]:
        """Convert a LIVR schema dict or JSON string into a Pydantic v2 BaseModel subclass."""
        schema_dict = load_livr_schema(schema)
        effective_base = base if base is not None else self.base

        # Merge forced selector fields (from variable_object / list_of_different_objects)
        effective_schema: dict[str, Any] = dict(schema_dict)
        if _forced_literals:
            for key in _forced_literals:
                effective_schema.setdefault(key, ["required"])

        field_definitions: dict[str, Any] = {}
        validators: dict[str, Any] = {}
        used_names: set[str] = set()
        livr_to_py: dict[str, str] = {}
        has_aliased_field = False

        for raw_field_name, raw_rules in effective_schema.items():
            if not isinstance(raw_field_name, str):
                raise InvalidSchemaError(
                    f"LIVR schema field names must be strings, got {raw_field_name!r}"
                )

            py_name, alias = _sanitize_field_name(raw_field_name, used_names, effective_base)
            livr_to_py[raw_field_name] = py_name
            if alias is not None:
                has_aliased_field = True

            spec = self._compile_field_spec(
                raw_rules,
                field_name=raw_field_name,
                python_name=py_name,
                model_name=name,
                alias=alias,
            )

            if _forced_literals and raw_field_name in _forced_literals:
                forced_val = _forced_literals[raw_field_name]
                spec.required = True
                spec.before_validators.clear()
                spec.set_type(Literal[forced_val], override=True)

            field_definitions[py_name] = spec.to_field_definition()

            for validator_name, validator_fn in spec.model_validators:
                validators[validator_name] = model_validator(mode="after")(validator_fn)

        merged_config = self._build_config(config, has_aliased_field)

        model_cls: type[BaseModel]
        if merged_config is not None and effective_base is not BaseModel:
            combined_cfg: dict[str, Any] = dict(getattr(effective_base, "model_config", {}))
            combined_cfg.update(merged_config)
            configured_base: type[BaseModel] = type(
                f"_{name}Base",
                (effective_base,),
                {"model_config": ConfigDict(**combined_cfg)},  # type: ignore[typeddict-item]
            )
            model_cls = create_model(
                name,
                __base__=configured_base,
                __validators__=validators or None,
                **field_definitions,
            )
        elif merged_config is not None:
            model_cls = create_model(
                name,
                __config__=ConfigDict(**merged_config),  # type: ignore[typeddict-item]
                __validators__=validators or None,
                **field_definitions,
            )
        else:
            model_cls = create_model(
                name,
                __base__=effective_base,
                __validators__=validators or None,
                **field_definitions,
            )

        setattr(model_cls, "__livr_field_map__", livr_to_py)  # noqa: B010
        return model_cls

    def _build_config(
        self,
        override_config: ConfigDict | None,
        has_aliased_field: bool,
    ) -> dict[str, Any] | None:
        if self.config is None and override_config is None and not has_aliased_field:
            return None

        merged: dict[str, Any] = {}
        if self.config:
            merged.update(self.config)
        if override_config:
            merged.update(override_config)
        if has_aliased_field:
            merged.setdefault("populate_by_name", True)
        return merged


def create_from_livr(
    schema: dict[str, Any] | str,
    *,
    name: str = "LivrModel",
    auto_trim: bool = False,
    base: type[BaseModel] = BaseModel,
    config: ConfigDict | None = None,
    custom_rules: Mapping[str, RuleHandler] | None = None,
    aliases: AliasInput | None = None,
) -> type[BaseModel]:
    """Create a Pydantic v2 BaseModel class from a LIVR schema dict or JSON string.

    Example:
        >>> UserModel = create_from_livr(
        ...     schema={
        ...         "name": ["required", "string"],
        ...         "email": ["required", "trim", "to_lc", "email"],
        ...         "age": ["positive_integer", {"max_number": 150}],
        ...     },
        ...     name="User",
        ... )
    """
    converter = LivrConverter(
        auto_trim=auto_trim,
        base=base,
        config=config,
        custom_rules=custom_rules,
        aliases=aliases,
    )
    return converter.create_model(schema, name=name)
