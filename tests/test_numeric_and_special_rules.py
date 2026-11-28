"""Tests for LIVR 2.0 numeric and special rules."""

from __future__ import annotations

import datetime

import pytest
from pydantic import ValidationError

from livr_to_pydantic import InvalidSchemaError, create_from_livr


class TestNumericRules:
    def test_integer_and_positive_integer(self) -> None:
        Model = create_from_livr(
            {
                "count": ["required", "integer"],
                "age": ["required", "positive_integer"],
                "opt_int": "integer",
            }
        )
        m = Model(count=-5, age="25")
        assert m.count == -5
        assert m.age == 25
        assert isinstance(m.age, int)
        assert m.opt_int is None

        # Reject zero/negative for positive_integer
        with pytest.raises(ValidationError):
            Model(count=0, age=0)
        with pytest.raises(ValidationError):
            Model(count=0, age=-1)

        # Reject bools for numeric rules
        with pytest.raises(ValidationError):
            Model(count=True, age=1)
        with pytest.raises(ValidationError):
            Model(count=1, age=True)

        # Reject non-integer floats & strings
        with pytest.raises(ValidationError):
            Model(count=1.5, age=1)
        with pytest.raises(ValidationError):
            Model(count="abc", age=1)

        # Optional typed field does not silently accept empty string
        with pytest.raises(ValidationError):
            Model(count=1, age=1, opt_int="")

    def test_decimal_and_positive_decimal(self) -> None:
        Model = create_from_livr(
            {
                "temp": ["required", "decimal"],
                "price": ["required", "positive_decimal"],
            }
        )
        m = Model(temp="-12.5", price=19.99)
        assert m.temp == -12.5
        assert m.price == 19.99
        assert isinstance(m.price, float)

        with pytest.raises(ValidationError):
            Model(temp=0, price=0)
        with pytest.raises(ValidationError):
            Model(temp=0, price=-0.01)
        with pytest.raises(ValidationError):
            Model(temp=False, price=1.0)

    def test_min_max_and_number_between_and_int_narrowing(self) -> None:
        Model = create_from_livr(
            {
                "score": ["required", {"number_between": [0, 100]}],
                "bounded_int_1": ["integer", {"min_number": 1}, {"max_number": 10}],
                "bounded_int_2": [{"min_number": 1}, "integer"],
            }
        )
        m = Model(score=50.5, bounded_int_1=5, bounded_int_2="7")
        assert m.score == 50.5
        assert m.bounded_int_1 == 5
        assert m.bounded_int_2 == 7
        assert isinstance(m.bounded_int_2, int)

        with pytest.raises(ValidationError):
            Model(score=-0.1)
        with pytest.raises(ValidationError):
            Model(score=100.1)
        with pytest.raises(ValidationError):
            Model(score=50, bounded_int_1=0)
        with pytest.raises(ValidationError):
            Model(score=50, bounded_int_1=11)
        with pytest.raises(ValidationError):
            Model(score=50, bounded_int_2=2.5)
        with pytest.raises(ValidationError):
            Model(score=True)

    def test_invalid_numeric_rule_args(self) -> None:
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"number_between": [10, 5]}})
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"min_number": "not-a-num"}})
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"max_number": True}})


class TestSpecialRules:
    def test_email(self) -> None:
        Model = create_from_livr({"email": ["required", "email"], "alt": "email"})
        m = Model(email="user.name+tag@example.co.uk")
        assert m.email == "user.name+tag@example.co.uk"
        assert m.alt is None

        for bad in (
            "not-an-email",
            "@example.com",
            "user@",
            "user@domain_with_underscore.com",
            "a@@b.com",
            "user@localhost",
            "",
        ):
            with pytest.raises(ValidationError):
                Model(email=bad)

    def test_url(self) -> None:
        Model = create_from_livr({"website": ["required", "url"]})
        for good in (
            "https://example.com",
            "http://example.com:8080/path?q=1#frag",
            "http://localhost:3000/api",
            "https://192.168.1.1/status",
        ):
            assert Model(website=good).website == good

        for bad in (
            "ftp://example.com",
            "not a url",
            "example.com",
            "http://",
            "https://example.com/" + "a" * 2100,
        ):
            with pytest.raises(ValidationError):
                Model(website=bad)

    def test_iso_date(self) -> None:
        Model = create_from_livr({"dob": ["required", "iso_date"], "opt_date": "iso_date"})
        m = Model(dob="2024-02-29")
        assert m.dob == datetime.date(2024, 2, 29)
        assert m.opt_date is None

        # Accepts datetime.date directly
        m2 = Model(dob=datetime.date(2026, 11, 29))
        assert m2.dob == datetime.date(2026, 11, 29)

        # Rejects invalid calendar date, timestamps, datetimes, wrong format
        for bad in (
            "2025-02-29",
            "2026-13-01",
            "29-11-2026",
            "2026-11-29T10:00:00",
            1700000000,
            datetime.datetime(2026, 11, 29, 10, 0),
        ):
            with pytest.raises(ValidationError):
                Model(dob=bad)

    def test_equal_to_field(self) -> None:
        Model = create_from_livr(
            {
                "password": ["required", {"min_length": 6}],
                "password2": ["required", {"equal_to_field": "password"}],
                "opt_confirm": {"equal_to_field": "password"},
            }
        )
        m = Model(password="secret123", password2="secret123")
        assert m.password2 == "secret123"
        assert m.opt_confirm is None

        m2 = Model(password="secret123", password2="secret123", opt_confirm="secret123")
        assert m2.opt_confirm == "secret123"

        with pytest.raises(ValidationError):
            Model(password="secret123", password2="different")
        with pytest.raises(ValidationError):
            Model(password="secret123", password2="secret123", opt_confirm="wrong")

    def test_equal_to_field_with_aliased_field_names(self) -> None:
        Model = create_from_livr(
            {
                "pass-word": ["required", "string"],
                "confirm-pass": ["required", {"equal_to_field": "pass-word"}],
            }
        )
        m = Model.model_validate({"pass-word": "abc", "confirm-pass": "abc"})
        assert m.pass_word == "abc"
        assert m.confirm_pass == "abc"

        with pytest.raises(ValidationError):
            Model.model_validate({"pass-word": "abc", "confirm-pass": "xyz"})
