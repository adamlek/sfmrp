"""Predict the flow and field types of a Spec without running it on the full data.

Types are inferred by running each operation
on a small sample of records and recording the type of every field after it.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice

from config import Spec, Step, format_step
from pipeline import STEP_FUNCTIONS, Record, read_jsonl

MISSING = "<missing>"

type Schema = dict[str, frozenset[str]]


@dataclass(frozen=True)
class StepReport:
    pipeline: int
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

    @property
    def ok(self) -> bool:
        return not any(report.error for report in self.reports)


def type_name(value: object) -> str:
    """Name a value's type, including element types for containers, e.g. `list[int]` or `dict[str, float]`."""
    match value:
        case list() | tuple() if value:
            return f"{type(value).__name__}[{format_types(frozenset(map(type_name, value)))}]"
        case dict() if value:
            keys = format_types(frozenset(map(type_name, value)))
            values = format_types(frozenset(map(type_name, value.values())))
            return f"dict[{keys}, {values}]"
        case _:
            return type(value).__name__


def infer_schema(records: list[Record]) -> Schema:
    """Map each field to the set of type names it holds, including MISSING if absent somewhere."""
    fields = dict.fromkeys(field for record in records for field in record)
    return {
        field: frozenset(type_name(record[field]) if field in record else MISSING for record in records)
        for field in fields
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


def summarize(step: Step, before: Schema, after: Schema | None) -> str:
    """One-line description, e.g. `map (a: int) -> a: float` or `filter d (apply)`."""
    if step.target is None:
        if step.in_vars is None:
            return f"keep when `{step.source}`"
        return f"{step.kind} {', '.join(step.in_vars)} (apply)"
    output = format_types(after.get(step.target, frozenset())) if after is not None else "?"
    if step.grouping is not None:
        return f"{format_step(step)} -> {output}"

    if step.in_vars is None:
        inputs = [f"`{step.source}`"]
    else:
        inputs = [f"{name}: {format_types(before.get(name, frozenset()))}" for name in step.in_vars]
    if step.kind == "reduce":
        inputs.insert(0, f"acc: {type_name(step.initial)}")
    kind = "set-var" if step.kind == "map" and step.in_vars is None else step.kind
    condition = f" when `{step.when.source}`" if step.when else ""
    return f"{kind} ({', '.join(inputs)}) -> {step.target}: {output}{condition}"


def missing_fields(step: Step, records: list[Record]) -> list[str]:
    return [name for name in (step.in_vars or ()) if any(name not in record for record in records)]


def check_step(
    records: list[Record], step: Step, pipeline: int, position: int
) -> tuple[list[Record], StepReport]:
    """Apply one step to the sample and report what happened to the records and their types."""
    before = infer_schema(records)

    def failed(error: str) -> tuple[list[Record], StepReport]:
        return records, StepReport(pipeline, position, summarize(step, before, None), len(records), None, (), error=error)

    if missing := missing_fields(step, records):
        return failed(f"field(s) {', '.join(missing)} not present in every record")
    try:
        result = list(STEP_FUNCTIONS[step.kind](records, step))
    except Exception as exc:
        return failed(f"{type_name(exc)}: {exc}")

    after = infer_schema(result)
    summary = summarize(step, before, after)
    if records and not result:
        note = "no sample records kept; later types are predicted from the unfiltered sample"
        return records, StepReport(pipeline, position, summary, len(records), 0, (), note=note)
    changes = side_changes(before, after, step.target)
    return result, StepReport(pipeline, position, summary, len(records), len(result), changes)


def check_spec(spec: Spec, sample_size: int) -> CheckResult:
    """Run every step on a sample of the data, stopping at the first error."""
    sample = list(islice(read_jsonl(spec.datafile), sample_size))
    records, reports = sample, []
    steps = ((p, i, step) for p, steps in enumerate(spec.pipelines, 1) for i, step in enumerate(steps, 1))
    for pipeline, position, step in steps:
        records, report = check_step(records, step, pipeline, position)
        reports.append(report)
        if report.error:
            break
    return CheckResult(len(sample), infer_schema(sample), infer_schema(records), tuple(reports))


def format_counts(records_in: int, records_out: int) -> str:
    unit = "record" if records_out == 1 else "records"
    return f"[{records_out} {unit}]" if records_in == records_out else f"[{records_in} -> {records_out} {unit}]"


def format_report(spec: Spec, result: CheckResult) -> Iterator[str]:
    yield f"Data: {spec.datafile}  [{result.sample_size} records sampled]"
    yield f"  {format_schema(result.input_schema)}"
    for report in result.reports:
        if report.position == 1:
            yield ""
            yield f"Pipeline {report.pipeline}"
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
