"""Execute a parsed `Spec` over a stream of JSONL records."""

from collections.abc import Callable, Iterable, Iterator
from copy import deepcopy
from functools import reduce
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, BinaryIO

import orjson

from config import Grouping, Spec, Step

type Record = dict[str, Any]
type Records = Iterable[Record]


def read_jsonl(path: Path) -> Iterator[Record]:
    with path.open("rb") as lines:
        for line_number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                record = orjson.loads(line)
            except orjson.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            yield record


def encode_jsonl_record(record: Record) -> bytes:
    options = orjson.OPT_APPEND_NEWLINE | orjson.OPT_NON_STR_KEYS
    return orjson.dumps(record, option=options)


def write_jsonl(records: Records, stream: BinaryIO) -> None:
    """Write UTF-8 JSONL; non-string dict keys (e.g. ints from a reduce) become strings, as with `json`."""
    stream.writelines(encode_jsonl_record(record) for record in records)


def save_jsonl(records: Records, path: Path) -> None:
    """Write via a temporary file, so a failing pipeline never leaves a partial or clobbered output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="wb", dir=path.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            write_jsonl(records, stream)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def apply_set_var(records: Records, step: Step) -> Records:
    """Write the operation result to the step's target field."""
    condition = step.when
    return (
        {**record, step.target: step.func(record)}
        if condition is None or condition.evaluate(record)
        else record
        for record in records
    )


def apply_keep(records: Records, step: Step) -> Records:
    """Keep records for which the expression is truthy."""
    return (record for record in records if step.func(record))


def apply_write(records: Records, step: Step) -> Records:
    """Project the fields that will be written for each output record."""
    return (step.func(record) for record in records)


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
        return [{step.target: reduce_by_key(records, step, step.grouping)}]

    result = reduce(step.func, records, deepcopy(step.initial))
    return [{step.target: result}]


STEP_FUNCTIONS: dict[str, Callable[[Records, Step], Records]] = {
    "set-var": apply_set_var,
    "keep": apply_keep,
    "reduce": apply_reduce,
    "write": apply_write,
}


def run_pipeline(records: Records, steps: tuple[Step, ...]) -> Records:
    return reduce(lambda current, step: STEP_FUNCTIONS[step.kind](current, step), steps, records)


def run(spec: Spec) -> Records:
    """Read the input and run the configured steps in order."""
    return run_pipeline(read_jsonl(spec.datafile), spec.steps)
