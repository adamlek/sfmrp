from collections.abc import Callable
from copy import deepcopy
from functools import reduce
from typing import Any

from sfmrp.config import Grouping, Spec, Step
from sfmrp.config.model import Selection
from sfmrp.field_lookup import SelectedFields, select_field

from .jsonl import Record, Records, read_jsonl


def run(spec: Spec) -> Records:
    return run_pipeline(read_jsonl(spec.datafile), spec.steps)


def run_pipeline(records: Records, steps: tuple[Step, ...]) -> Records:
    return reduce(lambda current, step: STEP_FUNCTIONS[step.kind](current, step), steps, records)


def apply_filter(records: Records, step: Step) -> Records:
    if step.selection is not None:
        return (record for record in records if step.func(select_row(record, step.selection)))
    return (record for record in records if step.func(record))


def apply_map(records: Records, step: Step) -> Records:
    return ({**record, **step.func(select_row(record, step.selection))} for record in records)


def select_row(record: Record, selection: Selection | None) -> Record:
    if selection is None:
        return record
    fields = SelectedFields()
    for name, field in selection:
        if isinstance(field, str) and field in record:
            fields[name] = record[field]
        else:
            fields[name] = select_field(record, field)
    return fields


def apply_write(records: Records, step: Step) -> Records:
    return (step.func(record) for record in records)


def apply_reduce(records: Records, step: Step) -> Records:
    if step.grouping is not None:
        return [{step.target: reduce_by_key(records, step, step.grouping)}]

    if step.selection is not None:
        records = (select_row(record, step.selection) for record in records)
    result = reduce(step.func, records, _new_accumulator(step))
    if step.finish is not None:
        result = step.finish.evaluate(accum=result)
    return [{step.target: result}]


def reduce_by_key(records: Records, step: Step, grouping: Grouping) -> dict[Any, Any]:
    groups = {}
    if step.selection is not None:
        records = (select_row(record, step.selection) for record in records)
    for record in records:
        key = grouping.key.evaluate(record)
        try:
            accumulator = groups[key]
        except KeyError:
            accumulator = _new_accumulator(step)
        groups[key] = step.func(accumulator, record)

    if step.finish is not None:
        for key, accumulator in groups.items():
            groups[key] = step.finish.evaluate(accum=accumulator)
    return groups


def _new_accumulator(step: Step) -> Any:
    if step.initial_factory is not None:
        return step.initial_factory()
    return deepcopy(step.initial)


STEP_FUNCTIONS: dict[str, Callable[[Records, Step], Records]] = {
    "filter": apply_filter,
    "map": apply_map,
    "reduce": apply_reduce,
    "write": apply_write,
}
