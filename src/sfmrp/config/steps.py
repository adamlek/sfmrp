from typing import Any

from .expressions import Functions
from .model import Step
from .reductions import parse_reduction
from .row_steps import parse_filter, parse_map


def parse_expression_step(options: dict[str, Any], functions: Functions) -> Step:
    match list(options.items()):
        case [("filter", fields)]:
            return parse_filter(fields, functions)
        case [("map", fields)]:
            return parse_map(fields, functions)
        case [("reduce", fields)]:
            return parse_reduction(fields, functions)
        case _:
            raise ValueError(f"expected one of 'filter', 'map', or 'reduce', got {list(options)}")
