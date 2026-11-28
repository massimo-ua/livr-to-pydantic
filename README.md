# livr-to-pydantic

Convert [LIVR (Language Independent Validation Rules)](https://livr-spec.org/) 2.0 JSON schemas (as used by [`python-validator-livr`](https://github.com/asholok/python-validator-livr)) into idiomatic **Pydantic v2** `BaseModel` classes.

## Features

- **Full LIVR 2.0 coverage**: all 35 built-in rules — common, string, numeric, special, metarules (`nested_object`, `list_of`, `list_of_objects`, `variable_object`, `list_of_different_objects`, `or`), and modifiers (`trim`, `to_lc`, `to_uc`, `remove`, `leave_only`, `default`).
- **Idiomatic Pydantic v2 & OpenAPI / JSON Schema**: emits proper Python types (`datetime.date`, `Literal`, discriminated `Union`, `Field` constraints, `format: "email"` / `"uri"` / `"date"`).
- **Zero extra runtime dependencies**: only `pydantic>=2.0`.
- **Extensible**: register custom rule handlers (`FieldSpec` hooks or `make_simple_rule`) and composite LIVR aliases via `LivrConverter`.
- **Order-aware modifiers & `auto_trim`**: preserves modifier placement before vs. after validation rules and propagates `auto_trim=True` to nested structures.

## Installation

```bash
# From PyPI (once published)
uv add livr-to-pydantic

# Or directly from GitHub
uv add git+https://github.com/massimo-ua/livr-to-pydantic.git@v0.1.0
```

## Quickstart

```python
from livr_to_pydantic import create_from_livr

livr_schema = {
    "name": ["required", "string", {"min_length": 2}],
    "email": ["required", "trim", "to_lc", "email"],
    "age": ["positive_integer", {"max_number": 150}],
    "role": [{"default": "user"}, {"one_of": ["user", "admin"]}],
    "address": {
        "nested_object": {
            "city": ["required", "string"],
            "zip": {"length_equal": 5},
        }
    },
}

UserModel = create_from_livr(schema=livr_schema, name="User")

user = UserModel.model_validate(
    {
        "name": "Ada",
        "email": "  Ada@Example.COM ",
        "age": "36",
        "address": {"city": "London", "zip": "12345"},
    }
)
assert user.email == "ada@example.com"
assert user.age == 36
assert user.role == "user"
```

`schema` can be either a Python `dict` or a JSON `str`.

## Custom Rules & Aliases

```python
from livr_to_pydantic import LivrConverter, make_simple_rule


def check_prefix(value: str, args: list[str]) -> str:
    prefix = args[0]
    if not value.startswith(prefix):
        raise ValueError(f"must start with {prefix!r}")
    return value


converter = LivrConverter(auto_trim=True)
converter.register_rule("starts_with", make_simple_rule(check_prefix, field_type=str))
converter.register_alias("adult_age", ["required", "positive_integer", {"min_number": 18}])

AccountModel = converter.create_model(
    {
        "code": ["required", {"starts_with": "ACC-"}],
        "age": "adult_age",
    },
    name="Account",
)
```

For full control over types, `Field` constraints, validators, or nested models, register a `RuleHandler(spec: FieldSpec, args: list[Any], converter: LivrConverter)` directly.

## Development

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run mypy src
```
