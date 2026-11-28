"""Core FieldSpec abstraction and rule-handler protocols."""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Any, Optional, Protocol

from pydantic import AfterValidator, BeforeValidator, Field
from pydantic.fields import FieldInfo

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter


# Type aliases for validators and model validators
ValueValidator = Callable[[Any], Any]
ModelValidatorFn = Callable[[Any], Any]


class RuleHandler(Protocol):
    """Protocol implemented by both built-in and custom LIVR rule handlers."""

    def __call__(
        self,
        spec: FieldSpec,
        args: list[Any],
        converter: LivrConverter,
    ) -> None: ...


def make_simple_rule(
    validator: Callable[[Any, list[Any]], Any],
    *,
    field_type: Any | None = None,
    mode: str = "after",
    json_schema_extra: dict[str, Any] | None = None,
) -> RuleHandler:
    """Wrap a plain ``(value, args) -> value`` validator callable into a RuleHandler.

    Args:
        validator: Function taking ``(value, rule_args)`` and returning the (possibly
            transformed) value or raising ``ValueError``.
        field_type: Optional Python type to assign to the field (e.g. ``str``).
        mode: ``"before"`` or ``"after"`` Pydantic validation.
        json_schema_extra: Optional JSON Schema metadata merged into ``Field``.
    """
    if mode not in ("before", "after"):
        raise ValueError(f"mode must be 'before' or 'after', got {mode!r}")

    def _handler(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
        del converter
        if field_type is not None:
            spec.set_type(field_type)
        if json_schema_extra:
            spec.json_schema_extra.update(json_schema_extra)

        captured_args = list(args)

        def _validate(value: Any) -> Any:
            if value is None:
                return value
            return validator(value, captured_args)

        if mode == "before":
            spec.add_before_validator(_validate)
        else:
            spec.mark_constraint_seen()
            spec.add_after_validator(_validate)

    return _handler


def _compose_sequential(validators: list[ValueValidator]) -> ValueValidator:
    """Compose validators into a single left-to-right pipeline."""
    if len(validators) == 1:
        return validators[0]

    fns = tuple(validators)

    def _pipeline(value: Any) -> Any:
        for fn in fns:
            value = fn(value)
        return value

    return _pipeline


def _make_default_factory(value: Any) -> Callable[[], Any]:
    snapshot = copy.deepcopy(value)

    def _factory() -> Any:
        return copy.deepcopy(snapshot)

    return _factory


@dataclass
class FieldSpec:
    """Mutable intermediate representation of a single Pydantic field built from LIVR rules."""

    field_name: str
    python_name: str
    model_name: str = "LivrModel"
    python_type: Any = None
    fallback_type: Any = None
    required: bool = False
    has_default: bool = False
    default_value: Any = None
    has_seen_constraint: bool = False

    # Field(...) constraints
    min_length: int | None = None
    max_length: int | None = None
    pattern: str | None = None
    gt: int | float | None = None
    ge: int | float | None = None
    lt: int | float | None = None
    le: int | float | None = None
    json_schema_extra: dict[str, Any] = field(default_factory=dict)

    # Ordered validator hooks
    before_validators: list[ValueValidator] = field(default_factory=list)
    after_validators: list[ValueValidator] = field(default_factory=list)
    model_validators: list[tuple[str, ModelValidatorFn]] = field(default_factory=list)

    # Optional field alias (used when LIVR key is not a valid Python identifier)
    alias: str | None = None

    def set_type(self, new_type: Any, *, override: bool = False) -> None:
        """Assign or refine the field's Python type."""
        if override or self.python_type is None:
            self.python_type = new_type

    def mark_constraint_seen(self) -> None:
        """Record that a type/format/constraint rule has been processed."""
        self.has_seen_constraint = True

    def add_before_validator(self, fn: ValueValidator) -> None:
        """Append a validator to run before Pydantic type validation (left-to-right)."""
        self.before_validators.append(fn)

    def add_after_validator(self, fn: ValueValidator) -> None:
        """Append a validator to run after Pydantic type validation (left-to-right)."""
        self.after_validators.append(fn)

    def add_modifier(self, fn: ValueValidator) -> None:
        """Attach a modifier respecting its placement relative to validation rules."""
        if self.has_seen_constraint:
            self.after_validators.append(fn)
        else:
            self.before_validators.append(fn)

    def add_model_validator(self, name: str, fn: ModelValidatorFn) -> None:
        """Register an after-model validator (e.g., for cross-field rules like equal_to_field)."""
        self.model_validators.append((name, fn))

    def set_min_length(self, value: int) -> None:
        self.min_length = value if self.min_length is None else max(self.min_length, value)

    def set_max_length(self, value: int) -> None:
        self.max_length = value if self.max_length is None else min(self.max_length, value)

    def set_gt(self, value: int | float) -> None:
        self.gt = value if self.gt is None else max(self.gt, value)

    def set_ge(self, value: int | float) -> None:
        self.ge = value if self.ge is None else max(self.ge, value)

    def set_lt(self, value: int | float) -> None:
        self.lt = value if self.lt is None else min(self.lt, value)

    def set_le(self, value: int | float) -> None:
        self.le = value if self.le is None else min(self.le, value)

    def resolve_base_type(self) -> Any:
        """Return the resolved non-optional base Python type."""
        if self.python_type is not None:
            return self.python_type
        if self.fallback_type is not None:
            return self.fallback_type
        return Any

    def _constraint_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        if self.min_length is not None:
            kwargs["min_length"] = self.min_length
        if self.max_length is not None:
            kwargs["max_length"] = self.max_length
        if self.pattern is not None:
            kwargs["pattern"] = self.pattern
        if self.gt is not None:
            kwargs["gt"] = self.gt
        if self.ge is not None:
            kwargs["ge"] = self.ge
        if self.lt is not None:
            kwargs["lt"] = self.lt
        if self.le is not None:
            kwargs["le"] = self.le
        if self.json_schema_extra:
            kwargs["json_schema_extra"] = dict(self.json_schema_extra)
        return kwargs

    def to_type_expression(self, *, allow_none: bool = False) -> Any:
        """Materialize this spec as a standalone type expression (for list_of / or items)."""
        base_type = self.resolve_base_type()
        constraints = self._constraint_kwargs()

        constrained_type: Any = (
            Annotated[base_type, Field(**constraints)] if constraints else base_type
        )

        target_type: Any = (
            Optional[constrained_type]  # noqa: UP045
            if allow_none and constrained_type is not Any
            else constrained_type
        )

        result_type: Any = target_type
        if self.before_validators:
            result_type = Annotated[
                result_type,
                BeforeValidator(_compose_sequential(self.before_validators)),
            ]
        if self.after_validators:
            result_type = Annotated[
                result_type,
                AfterValidator(_compose_sequential(self.after_validators)),
            ]
        return result_type

    def to_field_definition(self) -> tuple[Any, FieldInfo]:
        """Materialize this spec as a ``(type_annotation, FieldInfo)`` tuple for create_model."""
        is_optional = not self.required and not (
            self.has_default and self.default_value is not None
        )

        target_type = self.to_type_expression(allow_none=is_optional)

        field_kwargs: dict[str, Any] = {}
        if self.alias is not None:
            field_kwargs["alias"] = self.alias

        if self.has_default:
            if isinstance(self.default_value, (list, dict, set)):
                field_kwargs["default_factory"] = _make_default_factory(self.default_value)
            else:
                field_kwargs["default"] = self.default_value
        elif is_optional:
            field_kwargs["default"] = None

        return target_type, Field(**field_kwargs)
