from collections import deque
from collections.abc import Iterable
from copy import deepcopy
from functools import reduce
from typing import Any

from sfmrp.config import Grouping, Step
from sfmrp.field_lookup import FieldSelector, select_field

from .jsonl import Record, Records
from .selection import select_row


def apply_reduce(records: Records, step: Step) -> Records:
    assert step.selection is not None
    fields = tuple(field for _, field in step.selection)
    return ({**record, step.target: step.func(_row_values(record, fields))} for record in records)


def _row_values(record: Record, fields: tuple[FieldSelector, ...]) -> Iterable[Any]:
    if len(fields) == 1:
        value = select_field(record, fields[0])
        return iter(value) if isinstance(value, (list, tuple)) else (value,)
    return tuple(select_field(record, field) for field in fields)


def apply_stats(records: Records, step: Step) -> Records:
    if step.apply_to_field:
        assert step.selection is not None
        fields = tuple(field for _, field in step.selection)
        values = (tuple(select_field(record, field) for field in fields) for record in records)
        result = step.func(values)
        deque(values, maxlen=0)
        return [result if step.target is None else {step.target: result}]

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
