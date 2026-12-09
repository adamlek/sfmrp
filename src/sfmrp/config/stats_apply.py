from dataclasses import dataclass
from functools import partial
from keyword import iskeyword
from typing import Any

from sfmrp.ops import Operation
from sfmrp.ops.aggregates import apply_to_replayed_columns
from sfmrp.ops.expressions import compile_context_expression, referenced_fields

from .expressions import Functions, parse_named_function
from .model import Selection, Step
from .selection import parse_selection
from .yaml_values import Pairs, mapping, text, validate_keys


@dataclass(frozen=True)
class _Statistic:
    source: str
    evaluate: Operation
    fields: tuple[str, ...] = ()
    needs_replay: bool = False


def parse_stats_apply(options: dict[str, Any], functions: Functions) -> Step:
    target, outputs = _parse_outputs(options)
    selection = parse_selection(options, functions)
    if selection == ():
        raise ValueError("stats 'select' must name at least one field")
    statistics = {
        name: _parse_statistic(value, selection, functions) for name, value in outputs.items()
    }
    if selection is None:
        names = dict.fromkeys(field for statistic in statistics.values() for field in statistic.fields)
        selection = tuple((name, name) for name in names)
    return _build_step(target, statistics, selection)


def _parse_outputs(options: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    apply = options["apply"]
    if isinstance(apply, Pairs):
        if "into" in options:
            raise ValueError("stats with named 'apply' outputs cannot use 'into'")
        validate_keys("stats", options, {"apply"}, {"select"})
        outputs = mapping(apply, "stats apply")
        if not outputs:
            raise ValueError("stats apply needs at least one output field")
        return None, {text(name, "stats apply output field"): value for name, value in outputs.items()}

    validate_keys("stats", options, {"apply", "into"}, {"select"})
    target = text(options["into"], "stats output field")
    return target, {target: apply}


def _parse_statistic(value: Any, selection: Selection | None, functions: Functions) -> _Statistic:
    source = text(value, "stats apply function or expression").strip()
    if source.isidentifier() and not iskeyword(source):
        function = parse_named_function(source, "stats apply", functions).evaluate
        if selection is None or len(selection) != 1:
            raise ValueError(f"stats with a bare function must select exactly one field or use {source}(field)")
        name, _ = selection[0]
        return _Statistic(source, lambda columns: function(iter(columns[name])), needs_replay=function is len)

    expression = compile_context_expression(source, functions)
    fields = referenced_fields(source, functions) if selection is None else ()
    return _Statistic(source, lambda columns: expression(**columns), fields, needs_replay=True)


def _build_step(target: str | None, statistics: dict[str, _Statistic], selection: Selection) -> Step:
    if target is None:
        source = ", ".join(f"{name!r} = `{stat.source}`" for name, stat in statistics.items())

        def evaluate(columns: dict[str, Any]) -> dict[str, Any]:
            return {name: stat.evaluate(columns) for name, stat in statistics.items()}
    else:
        statistic = statistics[target]
        source, evaluate = statistic.source, statistic.evaluate

    names = tuple(name for name, _ in selection)
    if not names:
        operation = lambda rows: evaluate({})
    elif len(statistics) > 1 or any(stat.needs_replay for stat in statistics.values()):
        operation = partial(apply_to_replayed_columns, names=names, operation=evaluate)
    else:
        operation = lambda rows: evaluate({names[0]: (row[0] for row in rows)})
    return Step("stats", operation, source, target=target, selection=selection, apply_to_field=True)
