import builtins
from keyword import iskeyword
from typing import Any

from sfmrp.ops import Operation, compile_expression

from .model import RowExpression, Selection
from .yaml_values import Pairs, mapping, sequence, text

type Functions = dict[str, Operation]


def parse_row_expression(value: Any, label: str, functions: Functions) -> RowExpression:
    source = text(value, label).strip()
    return RowExpression(source, compile_expression(source, functions))


def parse_field_expressions(fields: Pairs, label: str, functions: Functions) -> RowExpression:
    expressions = {
        text(name, f"{label} field"): parse_row_expression(value, f"{label} field {name!r}", functions)
        for name, value in mapping(fields, f"{label} fields").items()
    }
    source = ", ".join(f"{name!r} = `{expr.source}`" for name, expr in expressions.items())
    return RowExpression(source, lambda row: {name: expr.evaluate(row) for name, expr in expressions.items()})


def parse_selection(options: dict[str, Any], functions: Functions) -> Selection | None:
    if "select" not in options:
        return None
    selection = options["select"]
    if isinstance(selection, Pairs):
        bindings = tuple(
            (name, text(field, "select field")) for name, field in mapping(selection, "select").items()
        )
    else:
        names = [text(field, "select field") for field in sequence(selection, "select")]
        bindings = tuple(zip(names, names))

    reserved = {"row", *functions, *vars(builtins)}
    seen = set()
    for name, _ in bindings:
        if not name.isidentifier() or iskeyword(name) or name in reserved:
            raise ValueError(f"invalid select name {name!r}; use an alias for the field")
        if name in seen:
            raise ValueError(f"duplicate select name {name!r}")
        seen.add(name)
    return bindings
