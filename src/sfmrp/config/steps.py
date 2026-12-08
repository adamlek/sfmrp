from collections.abc import Callable
from copy import deepcopy
from typing import Any

from sfmrp.ops import compile_expression

from .model import Grouping, RowExpression, Step
from .yaml_values import Pairs, mapping, text, to_plain


def parse_expression_step(options: dict[str, Any], functions: dict[str, Callable[..., Any]]) -> Step:
    if "set-var" in options and "to" in options:
        if options.keys() - {"set-var", "to", "when"}:
            raise ValueError("literal assignment accepts only 'set-var', 'to', and optional 'when'")
        target = text(options["set-var"], "set-var field")
        return _literal_assignment(target, options["to"], _assignment_condition(options, functions))

    match list(options.items()):
        case [("set-var", fields)]:
            return _parse_assignment(fields, functions)
        case [("keep", expression)]:
            return _parse_keep(expression, functions)
        case [("reduce", fields)]:
            return _parse_reduction(fields, functions)
        case _:
            raise ValueError("each step must contain exactly one of 'set-var', 'keep', or 'reduce'")


def _parse_assignment(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    assignments = mapping(fields, "set-var")
    if len(assignments) != 1:
        raise ValueError("set-var must assign exactly one field")
    target, assignment = next(iter(assignments.items()))
    text(target, "set-var field")
    if not isinstance(assignment, Pairs):
        source = text(assignment, "set-var expression").strip()
        return Step("set-var", compile_expression(source, functions), source, target=target)

    options = mapping(assignment, "set-var assignment")
    if options.keys() - {"value", "expression", "when"} or len(options.keys() & {"value", "expression"}) != 1:
        raise ValueError("set-var assignment needs exactly one of 'value' or 'expression', with optional 'when'")
    condition = _assignment_condition(options, functions)
    if "expression" in options:
        source = text(options["expression"], "set-var expression").strip()
        return Step("set-var", compile_expression(source, functions), source, target=target, when=condition)

    return _literal_assignment(target, options["value"], condition)


def _assignment_condition(
    options: dict[str, Any], functions: dict[str, Callable[..., Any]]
) -> RowExpression | None:
    if "when" not in options:
        return None
    return parse_row_expression(options["when"], "set-var condition", functions)


def _literal_assignment(target: str, value: Any, condition: RowExpression | None) -> Step:
    value = to_plain(value)
    return Step("set-var", lambda _row: deepcopy(value), repr(value), target=target, when=condition)


def _parse_keep(expression: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    if isinstance(expression, Pairs):
        options = mapping(expression, "keep")
        if options.keys() != {"when"}:
            raise ValueError("keep needs exactly 'when'")
        expression = options["when"]
    source = text(expression, "keep expression").strip()
    return Step("keep", compile_expression(source, functions), source)


def _parse_reduction(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    options = mapping(fields, "reduce")
    required = {"into", "initial", "update"}
    grouped = options.keys() == required | {"by", "value"}
    if not grouped and options.keys() != required:
        raise ValueError("reduce needs 'into', 'initial', and 'update', plus both 'by' and 'value' for a grouped reduction")

    grouping = None
    if grouped:
        grouping = Grouping(
            parse_row_expression(options["by"], "reduce by expression", functions),
            parse_row_expression(options["value"], "reduce value expression", functions),
        )
    target = text(options["into"], "reduce output field")
    source = text(options["update"], "reduce update expression").strip()
    return Step(
        "reduce", compile_expression(source, functions, reducer=True, grouped=grouped), source,
        target=target, initial=to_plain(options["initial"]), grouping=grouping,
    )


def parse_row_expression(value: Any, label: str, functions: dict[str, Callable[..., Any]]) -> RowExpression:
    source = text(value, label).strip()
    return RowExpression(source, compile_expression(source, functions))
