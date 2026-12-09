from typing import Any

from sfmrp.ops import compile_expression
from sfmrp.ops.expressions import compile_context_expression

from .expressions import Functions, parse_row_expression
from .model import Grouping, RowExpression, Step
from .selection import parse_selection
from .yaml_values import mapping, text, to_plain


def parse_reduction(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "reduce")
    required = {"into", "accum", "update"}
    optional = {"select", "by", "finish"}
    if unknown := options.keys() - (required | optional):
        raise ValueError(f"unknown reduce keys: {sorted(unknown)}")
    if missing := required - options.keys():
        raise ValueError(f"missing reduce keys: {sorted(missing)}")

    selection = parse_selection(options, functions)
    if selection is not None and "accum" in dict(selection):
        raise ValueError("reduce reserves 'accum' for the accumulator; use an alias for the field")
    grouping = None
    if "by" in options:
        grouping = Grouping(parse_row_expression(options["by"], "reduce by expression", functions))

    target = text(options["into"], "reduce output field")
    source = text(options["update"], "reduce update expression").strip()
    starting_value = to_plain(options["accum"])
    finish = _parse_finish(options, functions)
    initial_factory = None
    if isinstance(starting_value, str):
        starting_value = text(starting_value, "reduce accum expression").strip()
        initial_factory = compile_context_expression(starting_value, functions)

    return Step(
        "reduce", compile_expression(source, functions, reducer=True), source,
        target=target, initial=starting_value, grouping=grouping, selection=selection,
        initial_factory=initial_factory, finish=finish,
    )


def _parse_finish(options: dict[str, Any], functions: Functions) -> RowExpression | None:
    if "finish" not in options:
        return None
    source = text(options["finish"], "reduce finish expression").strip()
    return RowExpression(source, compile_context_expression(source, functions))
