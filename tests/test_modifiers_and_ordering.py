"""Tests for LIVR 2.0 modifiers, rule ordering, and auto_trim."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from livr_to_pydantic import create_from_livr


class TestModifiers:
    def test_trim_to_lc_to_uc(self) -> None:
        Model = create_from_livr(
            {
                "trimmed": ["trim"],
                "lower": ["trim", "to_lc", "email"],
                "upper": ["trim", "to_uc", {"eq": "USD"}],
            }
        )
        m = Model(trimmed="  hi  ", lower="  Alice@Example.COM ", upper=" usd ")
        assert m.trimmed == "hi"
        assert m.lower == "alice@example.com"
        assert m.upper == "USD"

    def test_remove_and_leave_only_including_regex_special_chars(self) -> None:
        Model = create_from_livr(
            {
                "phone": [{"remove": " -()[]\\^"}, {"length_equal": 10}],
                "digits": [{"leave_only": "0123456789"}, {"min_length": 4}],
            }
        )
        m = Model(phone="(050) 123-45-[67]", digits="ZIP: 90210-1234")
        assert m.phone == "0501234567"
        assert m.digits == "902101234"

    def test_default_scalar_and_mutable_isolation(self) -> None:
        Model = create_from_livr(
            {
                "role": [{"default": "user"}, {"one_of": ["user", "admin"]}],
                "tags": [{"default": [["general"]]}, {"list_of": "string"}],
                "count": [{"default": 0}, "integer"],
            }
        )
        m1 = Model()
        assert m1.role == "user"
        assert m1.tags == ["general"]
        assert m1.count == 0

        # Passing None or "" triggers default
        m2 = Model(role=None, tags=None, count=None)
        assert m2.role == "user"
        assert m2.tags == ["general"]
        assert m2.count == 0

        m3 = Model(role="")
        assert m3.role == "user"

        # Mutable defaults must not be shared across instances
        m1.tags.append("extra")
        assert m2.tags == ["general"]

    def test_modifier_before_numeric_does_not_force_str_type(self) -> None:
        Model = create_from_livr({"age": ["trim", "positive_integer"]})
        m = Model(age="  42  ")
        assert m.age == 42
        assert isinstance(m.age, int)


class TestModifierOrdering:
    def test_trim_before_vs_after_required(self) -> None:
        TrimFirst = create_from_livr({"name": ["trim", "required", "string"]})
        RequiredFirst = create_from_livr({"name": ["required", "trim", "string"]})

        with pytest.raises(ValidationError):
            TrimFirst(name="   ")

        assert TrimFirst(name="  Ada  ").name == "Ada"
        # In RequiredFirst, "   " is non-empty when required checks it, then trimmed to ""
        assert RequiredFirst(name="   ").name == ""

    def test_trim_before_vs_after_max_length(self) -> None:
        TrimBefore = create_from_livr({"code": ["trim", {"max_length": 3}]})
        TrimAfter = create_from_livr({"code": [{"max_length": 3}, "trim"]})

        assert TrimBefore(code="  abc  ").code == "abc"

        with pytest.raises(ValidationError):
            TrimAfter(code="  abc  ")
        assert TrimAfter(code=" a ").code == "a"

    def test_trim_before_default(self) -> None:
        Model = create_from_livr({"role": ["trim", {"default": "guest"}, "string"]})
        assert Model(role="   ").role == "guest"
        assert Model(role="  admin  ").role == "admin"


class TestAutoTrim:
    def test_auto_trim_propagates_to_nested_and_lists(self) -> None:
        Model = create_from_livr(
            {
                "name": ["required", "string"],
                "age": ["required", "positive_integer"],
                "tags": {"list_of": ["required", "string"]},
                "address": {
                    "nested_object": {
                        "city": ["required", "string"],
                    }
                },
            },
            auto_trim=True,
        )
        m = Model.model_validate(
            {
                "name": "  Alice  ",
                "age": " 30 ",
                "tags": ["  python ", " livr  "],
                "address": {"city": "  Kyiv  "},
            }
        )
        assert m.name == "Alice"
        assert m.age == 30
        assert m.tags == ["python", "livr"]
        assert m.address is not None
        assert m.address.city == "Kyiv"

        # Whitespace-only fails required when auto_trim=True
        with pytest.raises(ValidationError):
            Model.model_validate({"name": "   ", "age": 30})
        with pytest.raises(ValidationError):
            Model.model_validate({"name": "Alice", "age": 30, "address": {"city": "   "}})
