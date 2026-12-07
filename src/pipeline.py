"""Execute a parsed `Spec` over a stream of JSONL records."""

from collections.abc import Callable, Iterable, Iterator
from copy import deepcopy
from functools import reduce
from pathlib import Path
from typing import Any, BinaryIO

import orjson

from config import Grouping, Spec, Step

type Record = dict[str, Any]
type Records = Iterable[Record]


def read_jsonl(path: Path) -> Iterator[Record]:
    with path.open("rb") as lines:
        yield from (orjson.loads(line) for line in lines if line.strip())


def write_jsonl(records: Records, stream: BinaryIO) -> None:
    """Write UTF-8 JSONL; non-string dict keys (e.g. ints from a reduce) become strings, as with `json`."""
    options = orjson.OPT_APPEND_NEWLINE | orjson.OPT_NON_STR_KEYS
    stream.writelines(orjson.dumps(record, option=options) for record in records)


def save_jsonl(records: Records, path: Path) -> None:
    """Write via a temporary file, so a failing pipeline never leaves a partial or clobbered output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        with temporary.open("wb") as stream:
            write_jsonl(records, stream)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def select(record: Record, names: tuple[str, ...]) -> tuple[Any, ...]:
    return tuple(record[name] for name in names)


def step_arguments(record: Record, step: Step) -> tuple[Any, ...]:
    return (record,) if step.in_vars is None else select(record, step.in_vars)


def apply_map(records: Records, step: Step) -> Records:
    """Write the operation result to the step's target field."""
    condition = step.when
    return (
        {**record, step.target: step.func(*step_arguments(record, step))}
        if condition is None or condition.evaluate(record)
        else record
        for record in records
    )


def apply_filter(records: Records, step: Step) -> Records:
    """With `apply`, keep records where the operation is truthy; otherwise write its truth value."""
    if step.apply:
        return (record for record in records if step.func(*step_arguments(record, step)))
    return ({**record, step.target: bool(step.func(*step_arguments(record, step)))} for record in records)


def reduce_by_key(records: Records, step: Step, grouping: Grouping) -> dict[Any, Any]:
    groups = {}
    for record in records:
        key = grouping.key.evaluate(record)
        try:
            accumulator = groups[key]
        except KeyError:
            accumulator = deepcopy(step.initial)
        value = grouping.value.evaluate(record)
        groups[key] = step.func(accumulator, value, record)
    return groups


def apply_reduce(records: Records, step: Step) -> Records:
    """Fold into one result, with a fresh seed for the whole stream or each key."""
    if step.grouping is not None:
        return [{step.out_var: reduce_by_key(records, step, step.grouping)}]

    result = reduce(
        lambda acc, record: step.func(acc, *step_arguments(record, step)),
        records,
        deepcopy(step.initial),
    )
    return [{step.out_var: result}]


STEP_FUNCTIONS: dict[str, Callable[[Records, Step], Records]] = {
    "map": apply_map,
    "filter": apply_filter,
    "reduce": apply_reduce,
}


def run_pipeline(records: Records, steps: tuple[Step, ...]) -> Records:
    return reduce(lambda current, step: STEP_FUNCTIONS[step.kind](current, step), steps, records)


def run(spec: Spec) -> Records:
    """Run every pipeline in order, each one consuming the previous one's output."""
    return reduce(run_pipeline, spec.pipelines, read_jsonl(spec.datafile))
