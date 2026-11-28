"""Tests for LIVR 2.0 metarules: nested_object, list_of*, variable_object, or."""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ValidationError

from livr_to_pydantic import create_from_livr


class TestNestedAndListRules:
    def test_nested_object_multi_level(self) -> None:
        Model = create_from_livr(
            {
                "user": [
                    "required",
                    {
                        "nested_object": {
                            "name": ["required", "string"],
                            "address": {
                                "nested_object": {
                                    "city": ["required", "string"],
                                    "zip": {"length_equal": 5},
                                }
                            },
                        }
                    },
                ]
            },
            name="Order",
        )
        m = Model.model_validate(
            {
                "user": {
                    "name": "Alice",
                    "address": {"city": "Berlin", "zip": "10115"},
                }
            }
        )
        assert isinstance(m.user, BaseModel)
        assert m.user.name == "Alice"
        assert m.user.address.city == "Berlin"
        assert m.user.address.zip == "10115"

        with pytest.raises(ValidationError):
            Model.model_validate({"user": {"name": "Alice", "address": {"zip": "123"}}})

    def test_list_of_variants(self) -> None:
        Model = create_from_livr(
            {
                "single": {"list_of": "positive_integer"},
                "wrapped": {"list_of": [["trim", "to_lc", "email"]]},
                "unwrapped": {"list_of": ["string", {"min_length": 2}]},
                "matrix": {"list_of": {"list_of": "integer"}},
            }
        )
        m = Model(
            single=[1, "2", 3],
            wrapped=["  A@B.COM ", "c@d.org"],
            unwrapped=["ab", "cde"],
            matrix=[[1, 2], [3, 4]],
        )
        assert m.single == [1, 2, 3]
        assert m.wrapped == ["a@b.com", "c@d.org"]
        assert m.unwrapped == ["ab", "cde"]
        assert m.matrix == [[1, 2], [3, 4]]

        with pytest.raises(ValidationError):
            Model(single=[1, 0])
        with pytest.raises(ValidationError):
            Model(wrapped=["not-an-email"])
        with pytest.raises(ValidationError):
            Model(unwrapped=["x"])

    def test_list_of_objects(self) -> None:
        Model = create_from_livr(
            {
                "items": [
                    "required",
                    {
                        "list_of_objects": {
                            "sku": ["required", "string"],
                            "qty": ["required", "positive_integer"],
                        }
                    },
                ]
            },
            name="Cart",
        )
        m = Model.model_validate({"items": [{"sku": "A1", "qty": 2}, {"sku": "B2", "qty": "5"}]})
        assert len(m.items) == 2
        assert m.items[0].sku == "A1"
        assert m.items[1].qty == 5

        with pytest.raises(ValidationError):
            Model.model_validate({"items": [{"sku": "A1", "qty": 0}]})


class TestPolymorphicAndOrRules:
    def test_variable_object_required_and_optional(self) -> None:
        Model = create_from_livr(
            {
                "payment": [
                    "required",
                    {
                        "variable_object": [
                            "method",
                            {
                                "card": {
                                    "last4": ["required", {"length_equal": 4}],
                                },
                                "bank": {
                                    "method": ["required", {"eq": "bank"}],
                                    "iban": ["required", "string"],
                                },
                            },
                        ]
                    },
                ],
                "backup": {
                    "variable_object": [
                        "kind",
                        {
                            "email": {"address": ["required", "email"]},
                            "sms": {"phone": ["required", "string"]},
                        },
                    ]
                },
            },
            name="Checkout",
        )

        m_card = Model.model_validate({"payment": {"method": "card", "last4": "4242"}})
        assert m_card.payment.method == "card"
        assert m_card.payment.last4 == "4242"
        assert m_card.backup is None

        m_bank = Model.model_validate(
            {
                "payment": {"method": "bank", "iban": "DE89370400440532013000"},
                "backup": {"kind": "email", "address": "a@b.com"},
            }
        )
        assert m_bank.payment.method == "bank"
        assert m_bank.backup.address == "a@b.com"

        with pytest.raises(ValidationError):
            Model.model_validate({"payment": {"method": "crypto", "wallet": "0x1"}})
        with pytest.raises(ValidationError):
            Model.model_validate({"payment": {"method": "card", "last4": "12"}})

    def test_list_of_different_objects(self) -> None:
        Model = create_from_livr(
            {
                "events": [
                    "required",
                    {
                        "list_of_different_objects": [
                            "type",
                            {
                                "click": {
                                    "x": ["required", "integer"],
                                    "y": ["required", "integer"],
                                },
                                "pageview": {"url": ["required", "url"]},
                            },
                        ]
                    },
                ]
            },
            name="Analytics",
        )
        m = Model.model_validate(
            {
                "events": [
                    {"type": "click", "x": 10, "y": 20},
                    {"type": "pageview", "url": "https://example.com"},
                ]
            }
        )
        assert len(m.events) == 2
        assert m.events[0].type == "click"
        assert m.events[0].x == 10
        assert m.events[1].type == "pageview"
        assert m.events[1].url == "https://example.com"

        with pytest.raises(ValidationError):
            Model.model_validate({"events": [{"type": "unknown"}]})
        with pytest.raises(ValidationError):
            Model.model_validate({"events": [{"type": "pageview", "url": "bad-url"}]})

    def test_or_metarule(self) -> None:
        Model = create_from_livr(
            {
                "contact": ["required", {"or": ["email", "positive_integer"]}],
                "payload": {
                    "or": [
                        ["string", {"min_length": 5}],
                        {"nested_object": {"id": ["required", "positive_integer"]}},
                    ]
                },
            }
        )
        assert Model(contact="alice@example.com").contact == "alice@example.com"
        assert Model(contact=12345).contact == 12345
        assert Model(contact="a@b.com", payload="hello!").payload == "hello!"

        m_obj = Model.model_validate({"contact": "a@b.com", "payload": {"id": 9}})
        assert m_obj.payload.id == 9

        with pytest.raises(ValidationError):
            Model(contact="not-email-or-int")
        with pytest.raises(ValidationError):
            Model(contact=-5)
        with pytest.raises(ValidationError):
            Model(contact="a@b.com", payload="hi")

    def test_variable_object_with_auto_trim_and_aliased_selector(self) -> None:
        Model = create_from_livr(
            {
                "item": [
                    "required",
                    {
                        "variable_object": [
                            "item-type",
                            {
                                "book": {"title": ["required", "string"]},
                                "video": {"duration": ["required", "positive_integer"]},
                            },
                        ]
                    },
                ]
            },
            auto_trim=True,
        )
        m = Model.model_validate({"item": {"item-type": "book", "title": "  Dune  "}})
        assert m.item.item_type == "book"
        assert m.item.title == "Dune"

        # Unknown extra keys are ignored by default (matching LIVR)
        m2 = Model.model_validate(
            {
                "item": {"item-type": "video", "duration": " 120 ", "ignored": True},
                "extra_top": "ignored",
            }
        )
        assert m2.item.duration == 120
        assert not hasattr(m2, "extra_top")
