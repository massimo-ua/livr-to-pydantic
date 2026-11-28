"""Reference parity tests comparing create_from_livr against python-validator-livr (LIVR)."""

from __future__ import annotations

from typing import Any

import pytest
from LIVR.Validator import Validator as LivrValidator
from pydantic import ValidationError

from livr_to_pydantic import create_from_livr

PARITY_SCHEMAS: list[tuple[str, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]] = [
    (
        "user_registration",
        {
            "name": ["required", "string", {"min_length": 2}, {"max_length": 50}],
            "email": ["required", "trim", "to_lc", "email"],
            "age": ["required", "positive_integer", {"number_between": [18, 120]}],
            "gender": {"one_of": ["male", "female", "other"]},
            "password": ["required", {"min_length": 8}],
            "password2": ["required", {"equal_to_field": "password"}],
        },
        [
            {
                "name": "Alice",
                "email": "  Alice@Example.COM ",
                "age": 28,
                "gender": "female",
                "password": "password123",
                "password2": "password123",
            },
            {
                "name": "Bo",
                "email": "bo@test.org",
                "age": "18",
                "password": "longenough",
                "password2": "longenough",
            },
        ],
        [
            {
                "name": "A",
                "email": "alice@example.com",
                "age": 28,
                "password": "password123",
                "password2": "password123",
            },
            {
                "name": "Alice",
                "email": "bad-email",
                "age": 28,
                "password": "password123",
                "password2": "password123",
            },
            {
                "name": "Alice",
                "email": "alice@example.com",
                "age": 17,
                "password": "password123",
                "password2": "password123",
            },
            {
                "name": "Alice",
                "email": "alice@example.com",
                "age": 28,
                "password": "password123",
                "password2": "mismatch123",
            },
        ],
    ),
    (
        "nested_and_lists",
        {
            "title": ["required", "string"],
            "website": ["required", "url"],
            "tags": ["not_empty_list", {"list_of": ["required", "string"]}],
            "address": [
                "required",
                {
                    "nested_object": {
                        "city": ["required", "string"],
                        "zip": ["required", {"length_equal": 5}],
                    }
                },
            ],
            "items": [
                "required",
                {
                    "list_of_objects": {
                        "sku": ["required", "string"],
                        "price": ["required", "positive_decimal"],
                    }
                },
            ],
        },
        [
            {
                "title": "Store",
                "website": "https://shop.example.com/home",
                "tags": ["retail", "online"],
                "address": {"city": "Paris", "zip": "75001"},
                "items": [{"sku": "X1", "price": 9.99}, {"sku": "Y2", "price": "15.50"}],
            }
        ],
        [
            {
                "title": "Store",
                "website": "not-a-url",
                "tags": ["retail"],
                "address": {"city": "Paris", "zip": "75001"},
                "items": [{"sku": "X1", "price": 9.99}],
            },
            {
                "title": "Store",
                "website": "https://shop.example.com",
                "tags": [],
                "address": {"city": "Paris", "zip": "75001"},
                "items": [{"sku": "X1", "price": 9.99}],
            },
            {
                "title": "Store",
                "website": "https://shop.example.com",
                "tags": ["retail"],
                "address": {"city": "Paris", "zip": "750"},
                "items": [{"sku": "X1", "price": 9.99}],
            },
            {
                "title": "Store",
                "website": "https://shop.example.com",
                "tags": ["retail"],
                "address": {"city": "Paris", "zip": "75001"},
                "items": [{"sku": "X1", "price": -5}],
            },
        ],
    ),
    (
        "variable_object_and_or",
        {
            "contact": ["required", {"or": ["email", "positive_integer"]}],
            "target": [
                "required",
                {
                    "variable_object": [
                        "type",
                        {
                            "person": {
                                "type": ["required", {"eq": "person"}],
                                "full_name": ["required", "string"],
                            },
                            "company": {
                                "type": ["required", {"eq": "company"}],
                                "tax_id": ["required", {"length_equal": 10}],
                            },
                        },
                    ]
                },
            ],
        },
        [
            {
                "contact": "ceo@company.com",
                "target": {"type": "company", "tax_id": "1234567890"},
            },
            {
                "contact": 42,
                "target": {"type": "person", "full_name": "Jane Doe"},
            },
        ],
        [
            {
                "contact": "not-valid",
                "target": {"type": "person", "full_name": "Jane Doe"},
            },
            {
                "contact": "ceo@company.com",
                "target": {"type": "company", "tax_id": "short"},
            },
            {
                "contact": "ceo@company.com",
                "target": {"type": "alien", "planet": "Mars"},
            },
        ],
    ),
]


@pytest.mark.parametrize("case_name,schema,valid_inputs,invalid_inputs", PARITY_SCHEMAS)
def test_parity_with_python_validator_livr(
    case_name: str,
    schema: dict[str, Any],
    valid_inputs: list[dict[str, Any]],
    invalid_inputs: list[dict[str, Any]],
) -> None:
    livr_validator = LivrValidator(schema)
    Model = create_from_livr(schema, name=f"Parity_{case_name}")

    for payload in valid_inputs:
        livr_result = livr_validator.validate(payload)
        assert livr_result, (
            f"LIVR rejected valid payload in {case_name}: {livr_validator.get_errors()}"
        )
        pydantic_result = Model.model_validate(payload)
        dumped = pydantic_result.model_dump(exclude_none=True)
        assert dumped == livr_result

    for payload in invalid_inputs:
        livr_result = livr_validator.validate(payload)
        assert not livr_result, f"LIVR unexpectedly accepted invalid payload in {case_name}"
        with pytest.raises(ValidationError):
            Model.model_validate(payload)
