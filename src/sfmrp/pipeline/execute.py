from collections import deque
from collections.abc import Callable
from functools import reduce
from heapq import nlargest, nsmallest
from pathlib import Path

from sfmrp.config import Spec, Step

from .jsonl import ByteReadHandler, ParseErrorHandler, Records, read_jsonl, report_parse_error
from .reductions import apply_reduce, apply_stats
from .selection import select_row


def run(
    spec: Spec, *, output: Path | None = None, on_read: ByteReadHandler | None = None,
    on_error: ParseErrorHandler = report_parse_error,
) -> Records:
    records = read_jsonl(spec.datafile, exclude=spec.output_path(output), on_read=on_read, on_error=on_error)
    return run_pipeline(records, spec.steps)


def run_pipeline(records: Records, steps: tuple[Step, ...]) -> Records:
    return reduce(lambda current, step: STEP_FUNCTIONS[step.kind](current, step), steps, records)


def apply_filter(records: Records, step: Step) -> Records:
    if step.selection is not None:
        return (record for record in records if step.func(select_row(record, step.selection)))
    return (record for record in records if step.func(record))


def apply_map(records: Records, step: Step) -> Records:
    return ({**record, **step.func(select_row(record, step.selection))} for record in records)


def apply_write(records: Records, step: Step) -> Records:
    return (step.func(record) for record in records)


def apply_sort(records: Records, step: Step) -> Records:
    options = step.sort
    if options.take == 0:
        deque(records, maxlen=0)
        return []

    key = step.func
    if step.selection is not None:
        key = lambda record: step.func(select_row(record, step.selection))
    if options.take is None:
        return sorted(records, key=key, reverse=options.descending)
    select_ranked = nlargest if options.descending else nsmallest
    return select_ranked(options.take, records, key=key)


STEP_FUNCTIONS: dict[str, Callable[[Records, Step], Records]] = {
    "filter": apply_filter,
    "map": apply_map,
    "reduce": apply_reduce,
    "stats": apply_stats,
    "sort": apply_sort,
    "write": apply_write,
}
