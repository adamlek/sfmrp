from typing import Any

from sfmrp.ops import compile_expression
from sfmrp.ops.expressions import compile_context_expression

from .expressions import Functions, parse_named_function, parse_row_expression
from .model import Grouping, RowExpression, Step
from .selection import parse_selection
from .stats_apply import parse_stats_apply
from .yaml_values import mapping, text, to_plain, validate_keys


def parse_reduction(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "reduce")
    if options.keys() & {"accum", "update", "by", "finish"}:
        raise ValueError("use 'stats' for an accumulator across rows")
    validate_keys("reduce", options, {"apply", "into", "select"}, set())
    selection = parse_selection(options, functions)
    if not selection:
        raise ValueError("reduce must select at least one field")

    source = text(options["apply"], "reduce apply function").strip()
    operation = parse_named_function(source, "reduce apply", functions)
    target = text(options["into"], "reduce output field")
    return Step("reduce", operation.evaluate, operation.source, target=target, selection=selection)


def parse_stats(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "stats")
    if "apply" in options:
        return parse_stats_apply(options, functions)

    required = {"into", "accum", "update"}
    optional = {"select", "by", "finish"}
    validate_keys("stats", options, required, optional)

    selection = parse_selection(options, functions)
    if selection is not None and "accum" in dict(selection):
        raise ValueError("stats reserves 'accum' for the accumulator; use an alias for the field")
    grouping = None
    if "by" in options:
        grouping = Grouping(parse_row_expression(options["by"], "stats by expression", functions))

    target = text(options["into"], "stats output field")
    source = text(options["update"], "stats update expression").strip()
    starting_value = to_plain(options["accum"])
    finish = _parse_finish(options, functions)
    initial_factory = None
    if isinstance(starting_value, str):
        starting_value = text(starting_value, "stats accum expression").strip()
        initial_factory = compile_context_expression(starting_value, functions)

    return Step(
        "stats", compile_expression(source, functions, reducer=True), source,
        target=target, initial=starting_value, grouping=grouping, selection=selection,
        initial_factory=initial_factory, finish=finish,
    )


def _parse_finish(options: dict[str, Any], functions: Functions) -> RowExpression | None:
    if "finish" not in options:
        return None
    source = text(options["finish"], "stats finish expression").strip()
    return RowExpression(source, compile_context_expression(source, functions))
