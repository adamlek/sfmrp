from collections.abc import Iterator
from dataclasses import dataclass

from sfmrp.config import Spec, Step, format_step

from .schema import Schema, format_schema, format_types, type_name


@dataclass(frozen=True)
class CheckResult:
    sample_size: int
    input_schema: Schema
    output_schema: Schema
    reports: tuple[StepReport, ...]
    sampled: bool = False
    error: str | None = None
    parse_error_count: int = 0

    @property
    def ok(self) -> bool:
        return self.error is None and not any(report.error for report in self.reports)


@dataclass(frozen=True)
class StepReport:
    position: int
    summary: str
    records_in: int
    records_out: int | None
    changes: tuple[str, ...]
    note: str | None = None
    error: str | None = None


def format_report(spec: Spec, result: CheckResult) -> Iterator[str]:
    mode = "sampled" if result.sampled else "checked"
    yield f"Data: {spec.datafile}  [{result.sample_size} records {mode}]"
    yield f"  {format_schema(result.input_schema)}"
    if result.reports:
        yield ""
        yield "Steps"
    for report in result.reports:
        status = (
            f"ERROR: {report.error}" if report.error else format_counts(report.records_in, report.records_out)
        )
        yield f"  {report.position}. {report.summary}  {status}"
        yield from (f"     {line}" for line in report.changes)
        if report.note:
            yield f"     note: {report.note}"
    if result.parse_error_count:
        yield ""
        yield f"Malformed input rows: {result.parse_error_count}"
    if result.ok:
        yield ""
        yield f"Output: {format_schema(result.output_schema)}"
    elif result.error:
        yield ""
        yield f"ERROR: {result.error}"


def format_counts(records_in: int, records_out: int) -> str:
    unit = "record" if records_out == 1 else "records"
    return f"[{records_out} {unit}]" if records_in == records_out else f"[{records_in} -> {records_out} {unit}]"


def summarize(step: Step, after: Schema | None) -> str:
    summary = format_step(step)
    if step.target is None:
        return summary
    output = format_types(after.get(step.target, frozenset())) if after is not None else "?"
    return f"{summary} -> {output}"


def side_changes(before: Schema, after: Schema, target: str | None) -> tuple[str, ...]:
    added = [f"{f}: {format_types(t)}" for f, t in after.items() if f not in before and f != target]
    changed = [
        f"{f}: {format_types(before[f])} -> {format_types(t)}"
        for f, t in after.items()
        if f in before and before[f] != t and f != target
    ]
    removed = [f for f in before if f not in after]
    groups = (("added", added), ("changed", changed), ("removed", removed))
    return tuple(f"{label}: {', '.join(items)}" for label, items in groups if items)
