"""Validate pipeline operations and JSONL output without writing a file."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import islice

from config import Spec, Step, format_step
from pipeline import STEP_FUNCTIONS, Record, Records, encode_jsonl_record, read_jsonl

MISSING = "<missing>"
SCHEMA_SAMPLE_SIZE = 100

type Schema = dict[str, frozenset[str]]


@dataclass(frozen=True)
class StepReport:
    position: int
    summary: str
    records_in: int
    records_out: int | None
    changes: tuple[str, ...]
    note: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class CheckResult:
    sample_size: int
    input_schema: Schema
    output_schema: Schema
    reports: tuple[StepReport, ...]
    sampled: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and not any(report.error for report in self.reports)


def type_name(value: object, depth: int = 0) -> str:
    """Name a value's type, including element types for containers, e.g. `list[int]` or `dict[str, float]`."""
    name = type(value).__name__
    if depth >= 4:
        return name
    match value:
        case list() | tuple() if value:
            types = frozenset(type_name(item, depth + 1) for item in islice(value, SCHEMA_SAMPLE_SIZE))
            return f"{name}[{format_types(types)}]"
        case dict() if value:
            items = tuple(islice(value.items(), SCHEMA_SAMPLE_SIZE))
            keys = frozenset(type_name(key, depth + 1) for key, _ in items)
            values = frozenset(type_name(item, depth + 1) for _, item in items)
            return f"dict[{format_types(keys)}, {format_types(values)}]"
        case _:
            return name


@dataclass
class _RecordStats:
    count: int = 0
    types: dict[str, set[str]] = field(default_factory=dict)
    presence: dict[str, int] = field(default_factory=dict)

    def observe(self, record: Record) -> None:
        self.count += 1
        if self.count <= SCHEMA_SAMPLE_SIZE:
            for name, value in record.items():
                self.types.setdefault(name, set()).add(type_name(value))
                self.presence[name] = self.presence.get(name, 0) + 1

    def schema(self) -> Schema:
        sampled = min(self.count, SCHEMA_SAMPLE_SIZE)
        return {
            name: frozenset(types if self.presence[name] == sampled else types | {MISSING})
            for name, types in self.types.items()
        }


def format_types(types: frozenset[str]) -> str:
    return " | ".join(sorted(types)) if types else "?"


def format_schema(schema: Schema) -> str:
    return ", ".join(f"{field}: {format_types(types)}" for field, types in schema.items()) or "(empty)"


def side_changes(before: Schema, after: Schema, target: str | None) -> tuple[str, ...]:
    """Schema changes other than the step's own target field, which the summary already shows."""
    added = [f"{f}: {format_types(t)}" for f, t in after.items() if f not in before and f != target]
    changed = [
        f"{f}: {format_types(before[f])} -> {format_types(t)}"
        for f, t in after.items()
        if f in before and before[f] != t and f != target
    ]
    removed = [f for f in before if f not in after]
    groups = (("added", added), ("changed", changed), ("removed", removed))
    return tuple(f"{label}: {', '.join(items)}" for label, items in groups if items)


def summarize(step: Step, after: Schema | None) -> str:
    """Describe the step and any inferred output type."""
    if step.target is None:
        return format_step(step)
    output = format_types(after.get(step.target, frozenset())) if after is not None else "?"
    if step.grouping is not None:
        return f"{format_step(step)} -> {output}"

    inputs = [f"`{step.source}`"]
    if step.kind == "reduce":
        inputs.insert(0, f"acc: {type_name(step.initial)}")
    condition = f" when `{step.when.source}`" if step.when else ""
    return f"{step.kind} ({', '.join(inputs)}) -> {step.target}: {output}{condition}"


class _ValidationError(Exception):
    def __init__(self, message: str, position: int | None = None) -> None:
        super().__init__(message)
        self.position = position


def _checked_input(spec: Spec, sample_size: int | None, stats: _RecordStats) -> Iterator[Record]:
    try:
        source = read_jsonl(spec.datafile)
        records = source if sample_size is None else islice(source, sample_size)
        for record in records:
            stats.observe(record)
            yield record
    except Exception as exc:
        raise _ValidationError(f"input: {type_name(exc)}: {exc}") from exc


def _checked_step(
    records: Records, step: Step, position: int, stats: _RecordStats,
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
    spec: Spec, stats: list[_RecordStats], failure: _ValidationError | None,
) -> Iterator[StepReport]:
    for position, step in enumerate(spec.steps, 1):
        before, after = stats[position - 1], stats[position]
        if failure is not None and failure.position == position:
            error = f"input record {before.count}: {failure}" if before.count else str(failure)
            yield StepReport(position, summarize(step, None), before.count, None, (), error=error)
            return
        output_schema = after.schema()
        note = "no records kept" if step.kind == "keep" and before.count and not after.count else None
        changes = side_changes(before.schema(), output_schema, step.target)
        yield StepReport(position, summarize(step, output_schema), before.count, after.count, changes, note=note)


def check_spec(spec: Spec, sample_size: int | None = None) -> CheckResult:
    """Run the same operations as the pipeline and check that output can be serialized."""
    if sample_size is not None and sample_size < 0:
        raise ValueError("sample size must be non-negative")
    stats = [_RecordStats() for _ in range(len(spec.steps) + 1)]
    records = _checked_input(spec, sample_size, stats[0])
    for position, step in enumerate(spec.steps, 1):
        records = _checked_step(records, step, position, stats[position])
    failure = _validate_output(records)
    error = str(failure) if failure is not None and failure.position is None else None
    return CheckResult(
        stats[0].count, stats[0].schema(), stats[-1].schema(),
        tuple(_step_reports(spec, stats, failure)), sampled=sample_size is not None, error=error,
    )


def format_counts(records_in: int, records_out: int) -> str:
    unit = "record" if records_out == 1 else "records"
    return f"[{records_out} {unit}]" if records_in == records_out else f"[{records_in} -> {records_out} {unit}]"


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
    if result.ok:
        yield ""
        yield f"Output: {format_schema(result.output_schema)}"
    elif result.error:
        yield ""
        yield f"ERROR: {result.error}"
