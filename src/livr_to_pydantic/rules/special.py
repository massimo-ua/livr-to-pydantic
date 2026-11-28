"""LIVR 2.0 special rules: email, url, iso_date, equal_to_field."""

from __future__ import annotations

import datetime
import re
from typing import TYPE_CHECKING, Any

from pydantic_core import PydanticCustomError

from livr_to_pydantic.exceptions import InvalidSchemaError
from livr_to_pydantic.spec import FieldSpec, RuleHandler

if TYPE_CHECKING:
    from livr_to_pydantic.converter import LivrConverter

# Aligned with LIVR 2.0 email specification
_EMAIL_RE = re.compile(
    r"^(?:[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*|"
    r'"(?:[\x01-\x08\x0b\x0c\x0e-\x1f\x21\x23-\x5b\x5d-\x7f]|'
    r'\\[\x01-\x09\x0b\x0c\x0e-\x7f])*")@'
    r"(?:(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]*[a-z0-9])?|"
    r"\[(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}"
    r"(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?|[a-z0-9-]*[a-z0-9]:"
    r"(?:[\x01-\x08\x0b\x0c\x0e-\x1f\x21-\x5a\x53-\x7f]|"
    r"\\[\x01-\x09\x0b\x0c\x0e-\x7f])+)\])$",
    re.IGNORECASE,
)

_URL_RE = re.compile(
    r"^https?://"
    r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,63}\.?|[A-Z0-9-]{2,}\.?)|"
    r"localhost|"
    r"(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?))"
    r"(?::\d{1,5})?"
    r"(?:[/?#]\S*)?$",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_email(value: Any) -> Any:
    if value is None:
        return value
    if not isinstance(value, str) or len(value) > 254 or not _EMAIL_RE.match(value):
        raise PydanticCustomError("livr_email", "Invalid email address")
    local_part, _, domain = value.partition("@")
    if not local_part or len(local_part) > 64 or "@" in domain or "_" in domain:
        raise PydanticCustomError("livr_email", "Invalid email address")
    return value


def _validate_url(value: Any) -> Any:
    if value is None:
        return value
    if not isinstance(value, str) or len(value) >= 2083 or not _URL_RE.match(value):
        raise PydanticCustomError("livr_url", "Invalid URL")
    return value


def _validate_iso_date_input(value: Any) -> Any:
    if value is None:
        return value
    if isinstance(value, datetime.datetime):
        raise PydanticCustomError(
            "livr_iso_date",
            "Expected ISO date in YYYY-MM-DD format, got datetime",
        )
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str) and _ISO_DATE_RE.match(value):
        return value
    raise PydanticCustomError(
        "livr_iso_date",
        "Invalid ISO date; expected YYYY-MM-DD format",
    )


def rule_email(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(str)
    spec.json_schema_extra.setdefault("format", "email")
    spec.add_after_validator(_validate_email)


def rule_url(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(str)
    spec.json_schema_extra.setdefault("format", "uri")
    spec.add_after_validator(_validate_url)


def rule_iso_date(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del args, converter
    spec.mark_constraint_seen()
    spec.set_type(datetime.date)
    spec.add_before_validator(_validate_iso_date_input)


def rule_equal_to_field(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
    del converter
    if len(args) != 1 or not isinstance(args[0], str) or not args[0]:
        raise InvalidSchemaError(
            f"Rule 'equal_to_field' on field {spec.field_name!r} "
            f"expects a target field name, got {args!r}"
        )

    target_livr_field = args[0]
    source_py_name = spec.python_name
    source_livr_field = spec.field_name

    def _check_equal(model: Any) -> Any:
        source_value = getattr(model, source_py_name)
        if source_value is None:
            return model

        field_map: dict[str, str] = getattr(model.__class__, "__livr_field_map__", {})
        target_py_name = field_map.get(target_livr_field, target_livr_field)

        if hasattr(model, target_py_name):
            target_value = getattr(model, target_py_name)
        elif model.model_extra and target_livr_field in model.model_extra:
            target_value = model.model_extra[target_livr_field]
        else:
            target_value = None

        if source_value != target_value:
            raise PydanticCustomError(
                "livr_equal_to_field",
                "Field {field!r} must be equal to {target!r}",
                {"field": source_livr_field, "target": target_livr_field},
            )
        return model

    validator_name = f"_livr_equal_to_{source_py_name}_{len(spec.model_validators)}"
    spec.add_model_validator(validator_name, _check_equal)


SPECIAL_RULES: dict[str, RuleHandler] = {
    "email": rule_email,
    "url": rule_url,
    "iso_date": rule_iso_date,
    "equal_to_field": rule_equal_to_field,
}
