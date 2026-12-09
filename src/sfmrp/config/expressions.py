import builtins
from typing import Any

from sfmrp.ops import Operation, compile_expression

from .model import RowExpression
from .yaml_values import Pairs, mapping, text

type Functions = dict[str, Operation]


def parse_named_function(source: str, label: str, functions: Functions) -> RowExpression:
    operation = functions.get(source, vars(builtins).get(source))
    if not callable(operation):
        raise ValueError(f"{label} expects a built-in or configured function name, got {source!r}")
    return RowExpression(source, operation)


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
