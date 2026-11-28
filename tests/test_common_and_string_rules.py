"""Tests for LIVR 2.0 common and string rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from livr_to_pydantic import InvalidSchemaError, create_from_livr


class TestCommonRules:
    def test_required_accepts_non_empty_and_rejects_missing_none_empty(self) -> None:
        Model = create_from_livr({"name": "required"})

        assert Model(name="Alice").name == "Alice"
        assert Model(name=0).name == 0
        assert Model(name=False).name is False

        with pytest.raises(ValidationError):
            Model()
        with pytest.raises(ValidationError):
            Model(name=None)
        with pytest.raises(ValidationError):
            Model(name="")

    def test_not_empty_allows_missing_and_none_but_rejects_empty_string(self) -> None:
        Model = create_from_livr({"bio": ["not_empty", "string"]})

        assert Model().bio is None
        assert Model(bio=None).bio is None
        assert Model(bio="hello").bio == "hello"

        with pytest.raises(ValidationError):
            Model(bio="")

    def test_not_empty_list_standalone_and_with_list_of(self) -> None:
        SimpleModel = create_from_livr({"items": "not_empty_list"})
        assert SimpleModel(items=[1, "a"]).items == [1, "a"]

        for bad in ([], None, "", "not-a-list"):
            with pytest.raises(ValidationError):
                SimpleModel(items=bad)
        with pytest.raises(ValidationError):
            SimpleModel()

        TypedBefore = create_from_livr({"tags": ["not_empty_list", {"list_of": "string"}]})
        TypedAfter = create_from_livr({"tags": [{"list_of": "string"}, "not_empty_list"]})

        for cls in (TypedBefore, TypedAfter):
            assert cls(tags=["a", "b"]).tags == ["a", "b"]
            with pytest.raises(ValidationError):
                cls(tags=[])
            with pytest.raises(ValidationError):
                cls(tags=[123])
            with pytest.raises(ValidationError):
                cls()

    def test_any_object(self) -> None:
        Model = create_from_livr({"meta": "any_object", "req_meta": ["required", "any_object"]})

        m = Model(req_meta={"a": 1})
        assert m.meta is None
        assert m.req_meta == {"a": 1}

        m2 = Model(meta={"nested": [1, 2]}, req_meta={})
        assert m2.meta == {"nested": [1, 2]}
        assert m2.req_meta == {}

        with pytest.raises(ValidationError):
            Model(req_meta=[1, 2])
        with pytest.raises(ValidationError):
            Model(req_meta="not-a-dict")


class TestStringRules:
    def test_string_optional_and_required(self) -> None:
        Model = create_from_livr({"req": ["required", "string"], "opt": "string"})
        m = Model(req="ok")
        assert m.req == "ok"
        assert m.opt is None

        assert Model(req="ok", opt="").opt == ""

        with pytest.raises(ValidationError):
            Model(req=123)
        with pytest.raises(ValidationError):
            Model(req="")

    def test_eq_literal_and_float(self) -> None:
        Model = create_from_livr(
            {
                "status": ["required", {"eq": "active"}],
                "version": {"eq": 2},
                "ratio": {"eq": 1.5},
            }
        )
        m = Model(status="active", version=2, ratio=1.5)
        assert m.status == "active"
        assert m.version == 2
        assert m.ratio == 1.5

        with pytest.raises(ValidationError):
            Model(status="inactive")
        with pytest.raises(ValidationError):
            Model(status="active", version=3)
        with pytest.raises(ValidationError):
            Model(status="active", ratio=2.0)

    def test_one_of_flat_and_nested_list_and_floats(self) -> None:
        Model = create_from_livr(
            {
                "gender": ["required", {"one_of": ["male", "female", "other"]}],
                "tier": {"one_of": [["free", "pro"]]},
                "weight": {"one_of": [0.5, 1.0, 2.5]},
            }
        )
        m = Model(gender="male", tier="pro", weight=2.5)
        assert m.gender == "male"
        assert m.tier == "pro"
        assert m.weight == 2.5

        with pytest.raises(ValidationError):
            Model(gender="unknown")
        with pytest.raises(ValidationError):
            Model(gender="male", tier="enterprise")
        with pytest.raises(ValidationError):
            Model(gender="male", weight=3.0)

    def test_length_rules_and_tightest_merging(self) -> None:
        Model = create_from_livr(
            {
                "min_only": {"min_length": 3},
                "max_only": {"max_length": 5},
                "exact": {"length_equal": 4},
                "between": {"length_between": [2, 6]},
                "merged": [
                    {"min_length": 2},
                    {"min_length": 4},
                    {"max_length": 8},
                    {"max_length": 6},
                ],
            }
        )
        m = Model(min_only="abc", max_only="12345", exact="abcd", between="ab", merged="12345")
        assert m.exact == "abcd"

        with pytest.raises(ValidationError):
            Model(min_only="ab")
        with pytest.raises(ValidationError):
            Model(max_only="123456")
        with pytest.raises(ValidationError):
            Model(exact="abc")
        with pytest.raises(ValidationError):
            Model(exact="abcde")
        with pytest.raises(ValidationError):
            Model(between="a")
        with pytest.raises(ValidationError):
            Model(between="1234567")
        with pytest.raises(ValidationError):
            Model(merged="123")
        with pytest.raises(ValidationError):
            Model(merged="1234567")

    def test_like_standard_case_insensitive_multiple_and_lookahead(self) -> None:
        Model = create_from_livr(
            {
                "code": ["required", {"like": "^[A-Z]{2}-[0-9]{3}$"}],
                "tag": {"like": ["^hello", "i"]},
                "multi": [{"like": "[a-z]"}, {"like": "[0-9]"}],
                "password": {"like": r"^(?=.*[A-Z])(?=.*\d).{6,}$"},
            }
        )
        m = Model(code="AB-123", tag="HeLLo world", multi="abc1", password="Secret1")
        assert m.code == "AB-123"
        assert m.tag == "HeLLo world"

        with pytest.raises(ValidationError):
            Model(code="ab-123")
        with pytest.raises(ValidationError):
            Model(code="AB-123", tag="goodbye")
        with pytest.raises(ValidationError):
            Model(code="AB-123", multi="abcdef")
        with pytest.raises(ValidationError):
            Model(code="AB-123", password="secret")

    def test_multi_key_dict_and_empty_rules(self) -> None:
        Model = create_from_livr(
            {
                "username": {"min_length": 3, "max_length": 10},
                "anything": [],
                "anything_dict": {},
            }
        )
        m = Model(username="alice", anything=42, anything_dict={"k": "v"})
        assert m.username == "alice"
        assert m.anything == 42

        with pytest.raises(ValidationError):
            Model(username="ab")
        with pytest.raises(ValidationError):
            Model(username="a" * 11)

    def test_invalid_string_rule_args_raise_invalid_schema(self) -> None:
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"length_between": [5, 2]}})
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"min_length": -1}})
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"one_of": []}})
        with pytest.raises(InvalidSchemaError):
            create_from_livr({"x": {"like": "[unclosed"}})
