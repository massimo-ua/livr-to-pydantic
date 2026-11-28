"""Parsing and normalization utilities for LIVR JSON schemas and rule expressions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from livr_to_pydantic.exceptions import InvalidSchemaError


@dataclass(frozen=True, slots=True)
class ParsedRule:
    """Normalized representation of a single LIVR rule invocation."""

    name: str
    args: list[Any]


def load_livr_schema(schema: dict[str, Any] | str) -> dict[str, Any]:
    """Parse a LIVR schema from a Python dict or a JSON string."""
    if isinstance(schema, str):
        try:
            loaded = json.loads(schema)
        except json.JSONDecodeError as exc:
            raise InvalidSchemaError(f"Invalid JSON in LIVR schema: {exc}") from exc
        if not isinstance(loaded, dict):
            raise InvalidSchemaError(
                f"LIVR schema JSON root must be an object, got {type(loaded).__name__}"
            )
        return loaded

    if not isinstance(schema, dict):
        raise InvalidSchemaError(
            f"LIVR schema must be a dict or JSON string, got {type(schema).__name__}"
        )

    return schema


def parse_field_rules(raw_rules: Any, field_name: str | None = None) -> list[ParsedRule]:
    """Normalize any valid LIVR field rule expression into an ordered list of ParsedRule.

    Supports all LIVR forms:
    - Single rule string: ``"required"``
    - Dict with one or more rules: ``{"min_length": 3, "max_length": 10}``
    - List of strings and/or dicts: ``["required", {"max_length": 20}]``
    """
    location = f" for field {field_name!r}" if field_name else ""

    if isinstance(raw_rules, str):
        if not raw_rules:
            raise InvalidSchemaError(f"Empty rule name{location}")
        return [ParsedRule(name=raw_rules, args=[])]

    if isinstance(raw_rules, dict):
        return _parse_rule_dict(raw_rules, location)

    if isinstance(raw_rules, list):
        parsed: list[ParsedRule] = []
        for item in raw_rules:
            if isinstance(item, str):
                if not item:
                    raise InvalidSchemaError(f"Empty rule name{location}")
                parsed.append(ParsedRule(name=item, args=[]))
            elif isinstance(item, dict):
                parsed.extend(_parse_rule_dict(item, location))
            else:
                raise InvalidSchemaError(
                    f"Invalid rule entry {item!r}{location}: expected str or dict"
                )
        return parsed

    raise InvalidSchemaError(
        f"Invalid rule definition {raw_rules!r}{location}: expected str, dict, or list"
    )


def _parse_rule_dict(rule_dict: dict[str, Any], location: str) -> list[ParsedRule]:
    parsed: list[ParsedRule] = []
    for name, content in rule_dict.items():
        if not isinstance(name, str) or not name:
            raise InvalidSchemaError(f"Rule name must be a non-empty string{location}")
        args = list(content) if isinstance(content, list) else [content]
        parsed.append(ParsedRule(name=name, args=args))
    return parsed
