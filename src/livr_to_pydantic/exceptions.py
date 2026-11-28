"""Custom exceptions raised during LIVR schema conversion."""

from __future__ import annotations


class LivrConversionError(Exception):
    """Base exception for errors raised while converting a LIVR schema."""


class InvalidSchemaError(LivrConversionError):
    """Raised when a LIVR schema or rule definition is syntactically or semantically invalid."""


class UnknownRuleError(LivrConversionError):
    """Raised when a LIVR schema references an unregistered rule name."""

    def __init__(self, rule_name: str, field_name: str | None = None) -> None:
        self.rule_name = rule_name
        self.field_name = field_name
        location = f" on field {field_name!r}" if field_name else ""
        super().__init__(f"Unknown LIVR rule {rule_name!r}{location}")
