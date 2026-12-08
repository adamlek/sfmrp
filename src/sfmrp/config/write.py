from collections.abc import Callable
from typing import Any

from .model import Step
from .steps import parse_expression_step, parse_row_expression
from .yaml_values import Pairs, mapping, sequence, text


def parse_write(value: Any, functions: dict[str, Callable[..., Any]]) -> tuple[Step, ...]:
    operations: tuple[Step, ...] = ()
    fields = value
    if isinstance(value, Pairs):
        options = mapping(value, "write")
        if "fields" not in options or options.keys() - {"fields", "steps"}:
            raise ValueError("write needs 'fields' and accepts optional 'steps'")
        fields = options["fields"]
        operations = tuple(
            parse_expression_step(mapping(item, "write step"), functions)
            for item in sequence(options.get("steps", []), "write steps")
        )
    return (*operations, _write_projection(fields, functions))


def _write_projection(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    if isinstance(fields, Pairs):
        expressions = {
            text(name, "write field"): parse_row_expression(value, f"write field {name!r}", functions)
            for name, value in mapping(fields, "write fields").items()
        }
        source = ", ".join(f"{name!r} = `{expr.source}`" for name, expr in expressions.items())
        return Step("write", lambda row: {name: expr.evaluate(row) for name, expr in expressions.items()}, source)

    names = (fields,) if isinstance(fields, str) else tuple(sequence(fields, "write fields"))
    names = tuple(text(name, "write field") for name in names)
    if len(set(names)) != len(names):
        raise ValueError("write fields must be unique")
    return Step("write", lambda row: {name: row[name] for name in names}, ", ".join(map(repr, names)))
