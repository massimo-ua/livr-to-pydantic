"""Tests for public API, JSON string input, extensibility, aliases, and JSON Schema output."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from livr_to_pydantic import (
    FieldSpec,
    InvalidSchemaError,
    LivrConverter,
    UnknownRuleError,
    create_from_livr,
    make_simple_rule,
)


class TestPublicApiAndConfig:
    def test_json_string_schema_input(self) -> None:
        livr_json = json.dumps(
            {
                "name": ["required", "string"],
                "age": "positive_integer",
            }
        )
        UserModel = create_from_livr(schema=livr_json, name="User")
        assert UserModel.__name__ == "User"

        u = UserModel(name="Ada", age=36)
        assert u.name == "Ada"
        assert u.age == 36

    def test_invalid_json_or_non_dict_schema_raises(self) -> None:
        with pytest.raises(InvalidSchemaError):
            create_from_livr("{bad json")
        with pytest.raises(InvalidSchemaError):
            create_from_livr("[1, 2, 3]")
        with pytest.raises(InvalidSchemaError):
            create_from_livr(123)  # type: ignore[arg-type]

    def test_custom_base_and_config_combination(self) -> None:
        class CustomBase(BaseModel):
            model_config = ConfigDict(frozen=True)

            def greeting(self) -> str:
                return f"Hello, {getattr(self, 'name', '')}"

        Model = create_from_livr(
            {"name": ["required", "string"]},
            name="GreetUser",
            base=CustomBase,
            config=ConfigDict(extra="forbid"),
        )
        m = Model(name="Grace")
        assert isinstance(m, CustomBase)
        assert m.greeting() == "Hello, Grace"

        # frozen inherited from CustomBase
        with pytest.raises(ValidationError):
            m.name = "Other"  # type: ignore[misc]

        # extra="forbid" merged from config
        with pytest.raises(ValidationError):
            Model.model_validate({"name": "Grace", "unexpected": 1})

    def test_non_identifier_keyword_and_reserved_field_names(self) -> None:
        Model = create_from_livr(
            {
                "first-name": ["required", "string"],
                "class": ["required", "string"],
                "model_dump": "integer",
                "123": "string",
            }
        )
        # Validate via original LIVR JSON keys
        m = Model.model_validate({"first-name": "Ada", "class": "A", "model_dump": 7, "123": "ok"})
        assert m.first_name == "Ada"
        assert m.class_ == "A"
        assert m.field_model_dump == 7
        assert m.field_123 == "ok"

        # Also works via Python names thanks to populate_by_name=True
        m2 = Model(first_name="Bob", class_="B")
        assert m2.first_name == "Bob"
        assert m2.model_dump(by_alias=True)["first-name"] == "Bob"


class TestExtensibilityAndAliases:
    def test_unknown_rule_raises_unknown_rule_error(self) -> None:
        with pytest.raises(UnknownRuleError) as exc_info:
            create_from_livr({"phone": ["required", "unknown_phone_rule"]})

        assert exc_info.value.rule_name == "unknown_phone_rule"
        assert exc_info.value.field_name == "phone"

    def test_custom_rule_via_field_spec_hook_and_simple_helper(self) -> None:
        def rule_even_number(spec: FieldSpec, args: list[Any], converter: LivrConverter) -> None:
            del args, converter
            spec.mark_constraint_seen()
            spec.set_type(int)

            def _is_even(value: Any) -> Any:
                if value is not None and value % 2 != 0:
                    raise ValueError("must be an even integer")
                return value

            spec.add_after_validator(_is_even)

        def _check_prefix(value: Any, args: list[Any]) -> Any:
            prefix = args[0]
            if not str(value).startswith(prefix):
                raise ValueError(f"must start with {prefix!r}")
            return value

        converter = LivrConverter()
        converter.register_rule("even", rule_even_number)
        converter.register_rule(
            "starts_with",
            make_simple_rule(_check_prefix, field_type=str),
        )

        Model = converter.create_model(
            {
                "num": ["required", "even"],
                "sku": ["required", {"starts_with": "SKU-"}],
            }
        )
        m = Model(num=4, sku="SKU-99")
        assert m.num == 4
        assert m.sku == "SKU-99"

        with pytest.raises(ValidationError):
            Model(num=3, sku="SKU-99")
        with pytest.raises(ValidationError):
            Model(num=4, sku="BAD-99")

    def test_aliases_both_formats_nested_and_circular_detection(self) -> None:
        converter = LivrConverter(
            aliases={
                "adult_age": ["required", "positive_integer", {"min_number": 18}],
            }
        )
        converter.register_alias(
            {
                "name": "normalized_email",
                "rules": ["required", "trim", "to_lc", "email"],
            }
        )
        converter.register_alias("senior_age", ["adult_age", {"min_number": 65}])

        Model = converter.create_model(
            {
                "email": "normalized_email",
                "age": "adult_age",
                "mentor_age": "senior_age",
            }
        )
        m = Model(email="  ADA@Example.COM ", age=25, mentor_age=70)
        assert m.email == "ada@example.com"
        assert m.age == 25
        assert m.mentor_age == 70

        with pytest.raises(ValidationError):
            Model(email="a@b.com", age=16, mentor_age=70)
        with pytest.raises(ValidationError):
            Model(email="a@b.com", age=25, mentor_age=60)

        # Circular alias detection
        cyclic = LivrConverter(aliases={"a": "b", "b": "a"})
        with pytest.raises(InvalidSchemaError, match="Circular"):
            cyclic.create_model({"x": "a"})

    def test_create_from_livr_accepts_custom_rules_and_aliases_directly(self) -> None:
        def _check_p_code(value: Any, _args: list[Any]) -> Any:
            if not str(value).startswith("P-"):
                raise ValueError("bad")
            return value

        Model = create_from_livr(
            {"code": "product_code"},
            aliases=[{"name": "product_code", "rules": ["required", "trim", "to_uc", "is_p_code"]}],
            custom_rules={"is_p_code": make_simple_rule(_check_p_code, field_type=str)},
        )
        assert Model(code="  p-100  ").code == "P-100"
        with pytest.raises(ValidationError):
            Model(code="X-100")


class TestJsonSchemaGeneration:
    def test_idiomatic_json_schema_output(self) -> None:
        Model = create_from_livr(
            {
                "email": ["required", "email"],
                "website": "url",
                "dob": ["required", "iso_date"],
                "age": ["required", "positive_integer", {"max_number": 120}],
                "role": [{"default": "user"}, {"one_of": ["user", "admin"]}],
                "username": ["required", {"length_between": [3, 20]}, {"like": "^[a-z0-9_]+$"}],
                "payment": [
                    "required",
                    {
                        "variable_object": [
                            "type",
                            {
                                "card": {"last4": ["required", {"length_equal": 4}]},
                                "cash": {"currency": ["required", {"eq": "USD"}]},
                            },
                        ]
                    },
                ],
            },
            name="UserProfile",
        )

        js = Model.model_json_schema()
        props = js["properties"]

        assert set(js["required"]) == {"email", "dob", "age", "username", "payment"}
        assert props["email"]["format"] == "email"
        assert props["email"]["type"] == "string"

        # Optional url has format on the string branch of anyOf
        website_variants = props["website"]["anyOf"]
        assert {"type": "string", "format": "uri"} in website_variants

        assert props["dob"] == {"format": "date", "title": "Dob", "type": "string"}
        assert props["age"]["type"] == "integer"
        assert props["age"]["exclusiveMinimum"] == 0
        assert props["age"]["maximum"] == 120

        assert props["role"]["enum"] == ["user", "admin"]
        assert props["role"]["default"] == "user"

        assert props["username"]["minLength"] == 3
        assert props["username"]["maxLength"] == 20
        assert props["username"]["pattern"] == "^[a-z0-9_]+$"

        assert "discriminator" in props["payment"]
        assert props["payment"]["discriminator"]["propertyName"] == "type"
        assert "oneOf" in props["payment"]
