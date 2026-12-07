"""Parse a pipeline YAML file into a `Spec`."""

import importlib
import json
from collections.abc import Callable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from keyword import iskeyword
from pathlib import Path
from typing import Any

import yaml

from ops import compile_expression

class Pairs(list[tuple[Any, Any]]):
    """Keep YAML mapping entries separate so validation can detect duplicate keys."""


@dataclass(frozen=True)
class RowExpression:
    source: str
    evaluate: Callable[..., Any]


@dataclass(frozen=True)
class Grouping:
    key: RowExpression
    value: RowExpression


@dataclass(frozen=True)
class Step:
    kind: str
    func: Callable[..., Any]
    source: str
    target: str | None = None
    initial: Any = 0
    when: RowExpression | None = None
    grouping: Grouping | None = None


@dataclass(frozen=True)
class Spec:
    datafile: Path
    steps: tuple[Step, ...]
    output: Path | None = None


class _PairsLoader(yaml.SafeLoader):
    """SafeLoader that builds mappings as ordered (key, value) pairs."""


def _construct_pairs(loader: yaml.SafeLoader, node: yaml.MappingNode) -> Pairs:
    return Pairs(
        (loader.construct_object(key, deep=True), loader.construct_object(value, deep=True))
        for key, value in node.value
    )


def to_plain(value: Any) -> Any:
    """Turn loaded Pairs back into ordinary dicts, for values that are plain data such as `initial`."""
    match value:
        case Pairs():
            return {key: to_plain(item) for key, item in value}
        case list():
            return [to_plain(item) for item in value]
        case _:
            return value


_PairsLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_pairs)


def resolve_import(source: str) -> Callable[..., Any]:
    module_name, _, attr = source.rpartition(".")
    if not module_name or not attr:
        raise ValueError(f"expected a dotted function path like 'module.func', got {source!r}")
    func = getattr(importlib.import_module(module_name), attr)
    if not callable(func):
        raise ValueError(f"{source!r} is not callable")
    return func


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, Pairs):
        raise ValueError(f"{label} must be a mapping")
    result = {}
    for key, item in value:
        if not isinstance(key, str):
            raise ValueError(f"{label} keys must be strings")
        if key in result:
            raise ValueError(f"duplicate {label} key {key!r}")
        result[key] = item
    return result


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def _row_expression(value: Any, label: str, functions: dict[str, Callable[..., Any]]) -> RowExpression:
    source = _text(value, label).strip()
    return RowExpression(source, compile_expression(source, functions))


def _assignment_condition(
    options: dict[str, Any], functions: dict[str, Callable[..., Any]]
) -> RowExpression | None:
    if "when" not in options:
        return None
    return _row_expression(options["when"], "set-var condition", functions)


def _literal_assignment(target: str, value: Any, condition: RowExpression | None) -> Step:
    value = to_plain(value)
    return Step("set-var", lambda _row: deepcopy(value), repr(value), target=target, when=condition)


def _parse_assignment(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    assignments = _mapping(fields, "set-var")
    if len(assignments) != 1:
        raise ValueError("set-var must assign exactly one field")
    target, assignment = next(iter(assignments.items()))
    _text(target, "set-var field")
    if not isinstance(assignment, Pairs):
        source = _text(assignment, "set-var expression").strip()
        return Step("set-var", compile_expression(source, functions), source, target=target)

    options = _mapping(assignment, "set-var assignment")
    if options.keys() - {"value", "expression", "when"} or len(options.keys() & {"value", "expression"}) != 1:
        raise ValueError("set-var assignment needs exactly one of 'value' or 'expression', with optional 'when'")
    condition = _assignment_condition(options, functions)
    if "expression" in options:
        source = _text(options["expression"], "set-var expression").strip()
        return Step("set-var", compile_expression(source, functions), source, target=target, when=condition)

    return _literal_assignment(target, options["value"], condition)


def _parse_keep(expression: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    if isinstance(expression, Pairs):
        options = _mapping(expression, "keep")
        if options.keys() != {"when"}:
            raise ValueError("keep needs exactly 'when'")
        expression = options["when"]
    source = _text(expression, "keep expression").strip()
    return Step("keep", compile_expression(source, functions), source)


def _parse_reduction(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    options = _mapping(fields, "reduce")
    required = {"into", "initial", "update"}
    grouped = options.keys() == required | {"by", "value"}
    if not grouped and options.keys() != required:
        raise ValueError("reduce needs 'into', 'initial', and 'update', plus both 'by' and 'value' for a grouped reduction")

    grouping = None
    if grouped:
        grouping = Grouping(
            _row_expression(options["by"], "reduce by expression", functions),
            _row_expression(options["value"], "reduce value expression", functions),
        )
    target = _text(options["into"], "reduce output field")
    source = _text(options["update"], "reduce update expression").strip()
    return Step(
        "reduce", compile_expression(source, functions, reducer=True, grouped=grouped), source,
        target=target, initial=to_plain(options["initial"]), grouping=grouping,
    )


def _parse_expression_step(options: dict[str, Any], functions: dict[str, Callable[..., Any]]) -> Step:
    if "set-var" in options and "to" in options:
        if options.keys() - {"set-var", "to", "when"}:
            raise ValueError("literal assignment accepts only 'set-var', 'to', and optional 'when'")
        target = _text(options["set-var"], "set-var field")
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


def _sequence(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list) or isinstance(value, Pairs):
        raise ValueError(f"{label} must be a sequence")
    return value


def _write_projection(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    if isinstance(fields, Pairs):
        expressions = {
            _text(name, "write field"): _row_expression(value, f"write field {name!r}", functions)
            for name, value in _mapping(fields, "write fields").items()
        }
        source = ", ".join(f"{name!r} = `{expr.source}`" for name, expr in expressions.items())
        return Step("write", lambda row: {name: expr.evaluate(row) for name, expr in expressions.items()}, source)

    names = (fields,) if isinstance(fields, str) else tuple(_sequence(fields, "write fields"))
    names = tuple(_text(name, "write field") for name in names)
    if len(set(names)) != len(names):
        raise ValueError("write fields must be unique")
    return Step("write", lambda row: {name: row[name] for name in names}, ", ".join(map(repr, names)))


def _parse_write(value: Any, functions: dict[str, Callable[..., Any]]) -> tuple[Step, ...]:
    operations: tuple[Step, ...] = ()
    fields = value
    if isinstance(value, Pairs):
        options = _mapping(value, "write")
        if "fields" not in options or options.keys() - {"fields", "steps"}:
            raise ValueError("write needs 'fields' and accepts optional 'steps'")
        fields = options["fields"]
        operations = tuple(
            _parse_expression_step(_mapping(item, "write step"), functions)
            for item in _sequence(options.get("steps", []), "write steps")
        )
    return (*operations, _write_projection(fields, functions))


def _parse_steps(options: dict[str, Any], functions: dict[str, Callable[..., Any]]) -> tuple[Step, ...]:
    default_steps = [] if "write" in options else None
    entries = _sequence(options.get("steps", default_steps), "steps")
    steps = []
    for position, item in enumerate(entries, 1):
        step = _mapping(item, "step")
        if step.keys() == {"write"}:
            if position != len(entries) or "write" in options:
                raise ValueError("write must be the final step and may be specified only once")
            steps.extend(_parse_write(step["write"], functions))
        else:
            steps.append(_parse_expression_step(step, functions))
    if "write" in options:
        steps.extend(_parse_write(options["write"], functions))
    return tuple(steps)


def parse_spec(document: Pairs, base_dir: Path) -> Spec:
    """Build a Spec and resolve paths against the configuration directory."""
    options = _mapping(document, "configuration")
    if unknown := options.keys() - {"input", "output", "steps", "functions", "write"}:
        raise ValueError(f"unknown configuration keys: {sorted(unknown)}")
    datafile = _text(options.get("input"), "input")
    output = base_dir / _text(options["output"], "output") if "output" in options else None

    functions = {}
    for name, reference in _mapping(options.get("functions", Pairs()), "functions").items():
        if not name.isidentifier() or iskeyword(name) or name in {"acc", "row", "__builtins__", "__debug__"}:
            raise ValueError(f"invalid function name {name!r}")
        functions[name] = resolve_import(_text(reference, f"function {name!r}").strip())

    return Spec(base_dir / datafile, _parse_steps(options, functions), output=output)


def load_spec(path: Path) -> Spec:
    document = yaml.load(path.read_text(), Loader=_PairsLoader)
    return parse_spec(document, path.parent)


def format_step(step: Step) -> str:
    """Describe the configured operation on one line."""
    if step.kind == "reduce":
        initial = json.dumps(step.initial, default=str)
        grouping = ""
        if step.grouping is not None:
            grouping = f" by=`{step.grouping.key.source}` value=`{step.grouping.value.source}`"
        return f"reduce into={step.target}{grouping} initial={initial} update=`{step.source}`"
    if step.kind == "keep":
        return f"keep when `{step.source}`"
    if step.kind == "write":
        return f"write {step.source}" if step.source else "write empty records"
    condition = f" when `{step.when.source}`" if step.when else ""
    return f"set-var {step.target} to `{step.source}`{condition}"


def format_plan(spec: Spec) -> Iterator[str]:
    yield f"Data: {spec.datafile}"
    yield "Steps"
    yield from (f"  {position}. {format_step(step)}" for position, step in enumerate(spec.steps, start=1))
