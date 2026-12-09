from typing import Any

from .expressions import Functions, parse_field_expressions, parse_row_expression
from .model import SortOptions, Step
from .selection import parse_selection
from .yaml_values import Pairs, mapping, text


def parse_filter(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "filter")
    if "where" not in options or options.keys() - {"select", "where"}:
        raise ValueError("filter needs 'where' and accepts optional 'select'")
    predicate = parse_row_expression(options["where"], "filter where expression", functions)
    return Step("filter", predicate.evaluate, predicate.source, selection=parse_selection(options, functions))


def parse_map(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "map")
    if "apply" not in options or options.keys() - {"select", "apply", "into"}:
        raise ValueError("map needs 'apply' and accepts 'select' and 'into'")

    selection = parse_selection(options, functions)
    apply = options["apply"]
    if isinstance(apply, Pairs):
        if "into" in options:
            raise ValueError("map with named 'apply' outputs cannot use 'into'")
        if not apply:
            raise ValueError("map apply needs at least one output field")
        projection = parse_field_expressions(apply, "map apply", functions)
        return Step("map", projection.evaluate, projection.source, selection=selection)

    target = text(options.get("into"), "map into")
    expression = parse_row_expression(apply, "map apply expression", functions)
    return Step(
        "map", lambda row: {target: expression.evaluate(row)}, expression.source,
        target=target, selection=selection,
    )


def parse_sort(fields: Any, functions: Functions) -> Step:
    options = mapping(fields, "sort")
    if "by" not in options or options.keys() - {"by", "select", "order", "take"}:
        raise ValueError("sort needs 'by' and accepts optional 'select', 'order', and 'take'")
    order = options.get("order", "asc")
    if order not in ("asc", "desc"):
        raise ValueError("sort order must be 'asc' or 'desc'")
    take = options.get("take")
    if "take" in options and (type(take) is not int or take < 0):
        raise ValueError("sort take must be a non-negative integer")
    key = parse_row_expression(options["by"], "sort by expression", functions)
    return Step(
        "sort", key.evaluate, key.source, selection=parse_selection(options, functions),
        sort=SortOptions(descending=order == "desc", take=take),
    )
