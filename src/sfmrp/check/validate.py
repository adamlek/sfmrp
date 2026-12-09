from collections.abc import Iterator
from itertools import islice

from sfmrp.config import Spec, Step
from sfmrp.field_lookup import check_field_lookups
from sfmrp.pipeline.execute import STEP_FUNCTIONS
from sfmrp.pipeline.jsonl import Record, Records, encode_jsonl_record, read_jsonl

from .report import CheckResult, StepReport, side_changes, summarize
from .schema import RecordStats, type_name


def check_spec(spec: Spec, sample_size: int | None = None) -> CheckResult:
    if sample_size is not None and sample_size < 0:
        raise ValueError("sample size must be non-negative")
    stats = [RecordStats() for _ in range(len(spec.steps) + 1)]
    records = _checked_input(spec, sample_size, stats[0])
    for position, step in enumerate(spec.steps, 1):
        records = _checked_step(records, step, position, stats[position])
    with check_field_lookups():
        failure = _validate_output(records)
    error = str(failure) if failure is not None and failure.position is None else None
    return CheckResult(
        stats[0].count, stats[0].schema(), stats[-1].schema(),
        tuple(_step_reports(spec, stats, failure)), sampled=sample_size is not None, error=error,
    )


def _checked_input(spec: Spec, sample_size: int | None, stats: RecordStats) -> Iterator[Record]:
    try:
        source = read_jsonl(spec.datafile)
        records = source if sample_size is None else islice(source, sample_size)
        for record in records:
            stats.observe(record)
            yield record
    except Exception as exc:
        raise _ValidationError(f"input: {type_name(exc)}: {exc}") from exc


def _checked_step(
    records: Records, step: Step, position: int, stats: RecordStats,
) -> Iterator[Record]:
    try:
        for record in STEP_FUNCTIONS[step.kind](records, step):
            stats.observe(record)
            yield record
    except _ValidationError:
        raise
    except Exception as exc:
        raise _ValidationError(f"{type_name(exc)}: {exc}", position) from exc


def _validate_output(records: Records) -> _ValidationError | None:
    try:
        for number, record in enumerate(records, 1):
            try:
                encode_jsonl_record(record)
            except Exception as exc:
                return _ValidationError(f"output record {number}: {type_name(exc)}: {exc}")
    except _ValidationError as exc:
        return exc
    return None


def _step_reports(
    spec: Spec, stats: list[RecordStats], failure: _ValidationError | None,
) -> Iterator[StepReport]:
    for position, step in enumerate(spec.steps, 1):
        before, after = stats[position - 1], stats[position]
        if failure is not None and failure.position == position:
            error = f"input record {before.count}: {failure}" if before.count else str(failure)
            yield StepReport(position, summarize(step, None), before.count, None, (), error=error)
            return
        output_schema = after.schema()
        note = "no records kept" if step.kind == "filter" and before.count and not after.count else None
        changes = side_changes(before.schema(), output_schema, step.target)
        yield StepReport(position, summarize(step, output_schema), before.count, after.count, changes, note=note)


class _ValidationError(Exception):
    def __init__(self, message: str, position: int | None = None) -> None:
        super().__init__(message)
        self.position = position
