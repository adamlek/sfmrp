from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from sfmrp.config import Pairs, Step, parse_spec

from .execute import run_pipeline
from .jsonl import Record, RowParseError, encode_jsonl_record, parse_jsonl_lines


@dataclass(frozen=True)
class LineBatch:
    path: Path
    first_line: int
    payload: bytes


@dataclass(frozen=True)
class BatchResult:
    encoded: bytes
    records: list[Record]
    errors: list[RowParseError]
    failure: str | None
    input_bytes: int


_worker_steps: tuple[Step, ...] = ()
_encode_output = False


def initialize_worker(
    document: Pairs | None, base_dir: Path, input_path: Path, step_count: int, encode_output: bool,
) -> None:
    global _worker_steps, _encode_output
    if document is not None:
        spec = parse_spec(document, base_dir, input_path=input_path)
        _worker_steps = spec.steps[:step_count]
    _encode_output = encode_output


def process_batch(batch: LineBatch) -> BatchResult:
    errors: list[RowParseError] = []
    current_line = batch.first_line

    def numbered_lines() -> Iterator[tuple[int, bytes]]:
        nonlocal current_line
        for current_line, line in enumerate(BytesIO(batch.payload), batch.first_line):
            yield current_line, line

    records = parse_jsonl_lines(numbered_lines(), batch.path, errors.append)
    encoded = []
    results = []
    failure = None
    try:
        transformed = run_pipeline(records, _worker_steps)
        if _encode_output:
            encoded.extend(map(encode_jsonl_record, transformed))
        else:
            results.extend(transformed)
    except Exception as exc:
        failure = f"{batch.path}:{current_line}: {type(exc).__name__}: {exc}"
    return BatchResult(b"".join(encoded), results, errors, failure, len(batch.payload))
