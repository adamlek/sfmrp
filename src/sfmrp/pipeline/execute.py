from collections.abc import Callable
from copy import deepcopy
from functools import reduce
from typing import Any

from sfmrp.config import Grouping, Spec, Step

from .jsonl import Records, read_jsonl


def run(spec: Spec) -> Records:
    return run_pipeline(read_jsonl(spec.datafile), spec.steps)


def run_pipeline(records: Records, steps: tuple[Step, ...]) -> Records:
    return reduce(lambda current, step: STEP_FUNCTIONS[step.kind](current, step), steps, records)


def apply_set_var(records: Records, step: Step) -> Records:
    condition = step.when
    return (
        {**record, step.target: step.func(record)}
        if condition is None or condition.evaluate(record)
        else record
        for record in records
    )


def apply_keep(records: Records, step: Step) -> Records:
    return (record for record in records if step.func(record))


def apply_write(records: Records, step: Step) -> Records:
    return (step.func(record) for record in records)


def apply_reduce(records: Records, step: Step) -> Records:
    if step.grouping is not None:
        return [{step.target: reduce_by_key(records, step, step.grouping)}]

    result = reduce(step.func, records, deepcopy(step.initial))
    return [{step.target: result}]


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


STEP_FUNCTIONS: dict[str, Callable[[Records, Step], Records]] = {
    "set-var": apply_set_var,
    "keep": apply_keep,
    "reduce": apply_reduce,
    "write": apply_write,
}
