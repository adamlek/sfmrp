import importlib
from collections.abc import Callable
from keyword import iskeyword
from pathlib import Path
from typing import Any

from .model import Spec, Step
from .steps import parse_expression_step
from .write import parse_write
from .yaml_values import Pairs, load_yaml, mapping, sequence, text


def load_spec(path: Path, *, input_path: Path | None = None) -> Spec:
    return parse_spec(load_yaml(path), path.parent, input_path=input_path)


def parse_spec(document: Pairs, base_dir: Path, *, input_path: Path | None = None) -> Spec:
    options = mapping(document, "configuration")
    if unknown := options.keys() - {"input", "output", "steps", "functions", "write"}:
        raise ValueError(f"unknown configuration keys: {sorted(unknown)}")
    if input_path is None:
        if "input" not in options:
            raise ValueError("input is required in the pipeline or via --input")
        input_path = base_dir / text(options["input"], "input")
    output = base_dir / text(options["output"], "output") if "output" in options else None

    functions = {}
    for name, reference in mapping(options.get("functions", Pairs()), "functions").items():
        if not name.isidentifier() or iskeyword(name) or name in {"acc", "row", "__builtins__", "__debug__"}:
            raise ValueError(f"invalid function name {name!r}")
        functions[name] = resolve_import(text(reference, f"function {name!r}").strip())

    return Spec(input_path, _parse_steps(options, functions), output=output)


def _parse_steps(options: dict[str, Any], functions: dict[str, Callable[..., Any]]) -> tuple[Step, ...]:
    default_steps = [] if "write" in options else None
    entries = sequence(options.get("steps", default_steps), "steps")
    steps = []
    for position, item in enumerate(entries, 1):
        step = mapping(item, "step")
        if step.keys() == {"write"}:
            if position != len(entries) or "write" in options:
                raise ValueError("write must be the final step and may be specified only once")
            steps.extend(parse_write(step["write"], functions))
        else:
            steps.append(parse_expression_step(step, functions))
    if "write" in options:
        steps.extend(parse_write(options["write"], functions))
    return tuple(steps)


def resolve_import(source: str) -> Callable[..., Any]:
    if source == "ops.sum_products":
        source = "sfmrp.ops.sum_products"
    module_name, _, attr = source.rpartition(".")
    if not module_name or not attr:
        raise ValueError(f"expected a dotted function path like 'module.func', got {source!r}")
    func = getattr(importlib.import_module(module_name), attr)
    if not callable(func):
        raise ValueError(f"{source!r} is not callable")
    return func
