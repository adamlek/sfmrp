"""Parse a pipeline YAML file into a `Spec`.

The README format repeats the `pipeline` key, which a normal YAML mapping
would collapse into one entry. We therefore load every mapping as an ordered
list of (key, value) pairs, keeping both the duplicates and their order.
"""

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

STEP_KINDS = frozenset({"map", "filter", "reduce"})


class Pairs(list[tuple[Any, Any]]):
    """A YAML mapping as ordered (key, value) pairs, so repeated keys survive.

    A distinct type, so `to_plain` can tell a loaded mapping apart from a YAML list.
    """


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
    in_vars: tuple[str, ...] | None  # None passes the entire row to an expression.
    func: Callable[..., Any]
    source: str
    out_var: str | None = None
    initial: Any = 0
    apply: bool = False
    when: RowExpression | None = None
    grouping: Grouping | None = None

    @property
    def target(self) -> str | None:
        """The field this step writes to, or None for a filter that only selects records."""
        if self.kind == "filter" and self.apply:
            return None
        if self.kind == "reduce":
            return self.out_var
        return self.out_var or (self.in_vars[0] if self.in_vars else None)


@dataclass(frozen=True)
class Spec:
    datafile: Path
    pipelines: tuple[tuple[Step, ...], ...]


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


def parse_in_vars(raw: str | list[str]) -> tuple[str, ...]:
    """Accept either `a, b, d` or a YAML list `[a, b, d]`."""
    names = raw.split(",") if isinstance(raw, str) else raw
    return tuple(name.strip() for name in names if name.strip())


def resolve_func(source: str) -> Callable[..., Any]:
    """Turn a lambda expression or a dotted import path into a callable.

    Lambdas are evaluated with `eval`, so only run trusted config files.
    """
    source = source.strip()
    if source.startswith("lambda"):
        return eval(source, {})
    return resolve_import(source)


def resolve_import(source: str) -> Callable[..., Any]:
    module_name, _, attr = source.rpartition(".")
    if not module_name or not attr:
        raise ValueError(f"expected a dotted function path like 'module.func', got {source!r}")
    func = getattr(importlib.import_module(module_name), attr)
    if not callable(func):
        raise ValueError(f"{source!r} is not callable")
    return func


def parse_step(kind: str, fields: Pairs) -> Step:
    if kind not in STEP_KINDS:
        raise ValueError(f"Unknown step {kind!r}, expected one of {sorted(STEP_KINDS)}")
    options = dict(fields)
    if "func" not in options or "in_vars" not in options:
        raise ValueError(f"{kind} step needs both 'in_vars' and 'func'")

    in_vars = parse_in_vars(options["in_vars"])
    out_var = options.get("out_var")
    apply = options.get("apply", False)
    if not isinstance(apply, bool):
        raise ValueError(f"'apply' must be true or false, got {apply!r}")
    if apply and kind != "filter":
        raise ValueError(f"'apply' is only valid on filter steps, not {kind}")
    if not in_vars:
        raise ValueError(f"{kind} step has no in_vars")
    if kind == "reduce" and out_var is None:
        raise ValueError("reduce step needs an 'out_var'")
    writes_per_record = kind == "map" or (kind == "filter" and not apply)
    if writes_per_record and len(in_vars) > 1 and out_var is None:
        raise ValueError(f"{kind} step with several in_vars needs an 'out_var'")

    return Step(
        kind=kind,
        in_vars=in_vars,
        func=resolve_func(options["func"]),
        source=options["func"].strip(),
        out_var=out_var,
        initial=to_plain(options.get("initial", 0)),
        apply=apply,
    )


def parse_pipeline(steps: Pairs) -> tuple[Step, ...]:
    return tuple(parse_step(kind, fields) for kind, fields in steps)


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
    return Step("map", None, lambda _row: deepcopy(value), repr(value), out_var=target, when=condition)


def _parse_assignment(fields: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    assignments = _mapping(fields, "set-var")
    if len(assignments) != 1:
        raise ValueError("set-var must assign exactly one field")
    target, assignment = next(iter(assignments.items()))
    _text(target, "set-var field")
    if not isinstance(assignment, Pairs):
        source = _text(assignment, "set-var expression").strip()
        return Step("map", None, compile_expression(source, functions), source, out_var=target)

    options = _mapping(assignment, "set-var assignment")
    if options.keys() - {"value", "expression", "when"} or len(options.keys() & {"value", "expression"}) != 1:
        raise ValueError("set-var assignment needs exactly one of 'value' or 'expression', with optional 'when'")
    condition = _assignment_condition(options, functions)
    if "expression" in options:
        source = _text(options["expression"], "set-var expression").strip()
        return Step("map", None, compile_expression(source, functions), source, out_var=target, when=condition)

    return _literal_assignment(target, options["value"], condition)


def _parse_keep(expression: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    if isinstance(expression, Pairs):
        options = _mapping(expression, "keep")
        if options.keys() != {"when"}:
            raise ValueError("keep needs exactly 'when'")
        expression = options["when"]
    source = _text(expression, "keep expression").strip()
    return Step("filter", None, compile_expression(source, functions), source, apply=True)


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
        "reduce", None, compile_expression(source, functions, reducer=True, grouped=grouped), source,
        out_var=target, initial=to_plain(options["initial"]), grouping=grouping,
    )


def _parse_expression_step(value: Any, functions: dict[str, Callable[..., Any]]) -> Step:
    options = _mapping(value, "step")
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


def _parse_steps_spec(document: Pairs, base_dir: Path) -> Spec:
    options = _mapping(document, "configuration")
    if unknown := options.keys() - {"input", "steps", "functions"}:
        raise ValueError(f"unknown configuration keys: {sorted(unknown)}")
    datafile = _text(options.get("input"), "input")
    steps = options.get("steps")
    if not isinstance(steps, list) or isinstance(steps, Pairs):
        raise ValueError("steps must be a sequence")

    functions = {}
    for name, reference in _mapping(options.get("functions", Pairs()), "functions").items():
        if not name.isidentifier() or iskeyword(name) or name in {"acc", "row", "__builtins__", "__debug__"}:
            raise ValueError(f"invalid function name {name!r}")
        functions[name] = resolve_import(_text(reference, f"function {name!r}").strip())

    return Spec(base_dir / datafile, (tuple(_parse_expression_step(step, functions) for step in steps),))


def parse_spec(document: Pairs, base_dir: Path) -> Spec:
    """Build a Spec in either configuration format."""
    if not isinstance(document, Pairs):
        raise ValueError("configuration must be a mapping")
    if any(key in ("input", "steps", "functions") for key, _ in document):
        return _parse_steps_spec(document, base_dir)

    datafiles = [value for key, value in document if key == "datafile"]
    if len(datafiles) != 1:
        raise ValueError("config needs exactly one 'datafile'")
    unknown = {key for key, _ in document} - {"datafile", "pipeline"}
    if unknown:
        raise ValueError(f"Unknown top-level keys: {sorted(unknown)}")

    return Spec(
        datafile=base_dir / datafiles[0],
        pipelines=tuple(parse_pipeline(value) for key, value in document if key == "pipeline"),
    )


def load_spec(path: Path) -> Spec:
    document = yaml.load(path.read_text(), Loader=_PairsLoader)
    return parse_spec(document, path.parent)


def format_step(step: Step) -> str:
    """One-line description of a step's settings, e.g. `map in_vars=(a, b) out_var=ab func=`...``."""
    if step.in_vars is None:
        if step.kind == "reduce":
            initial = json.dumps(step.initial, default=str)
            grouping = ""
            if step.grouping is not None:
                grouping = f" by=`{step.grouping.key.source}` value=`{step.grouping.value.source}`"
            return f"reduce into={step.target}{grouping} initial={initial} update=`{step.source}`"
        if step.kind == "filter":
            return f"keep when `{step.source}`"
        condition = f" when `{step.when.source}`" if step.when else ""
        return f"set-var {step.target} to `{step.source}`{condition}"

    parts = [step.kind, f"in_vars=({', '.join(step.in_vars)})"]
    if step.target:
        parts.append(f"out_var={step.target}")
    if step.apply:
        parts.append("apply=true")
    if step.kind == "reduce":
        parts.append(f"initial={json.dumps(step.initial, default=str)}")
    parts.append(f"func=`{step.source}`")
    return " ".join(parts)


def format_plan(spec: Spec) -> Iterator[str]:
    yield f"Data: {spec.datafile}"
    for number, steps in enumerate(spec.pipelines, start=1):
        yield f"Pipeline {number}"
        yield from (f"  {position}. {format_step(step)}" for position, step in enumerate(steps, start=1))
