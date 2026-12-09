import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, BinaryIO

import orjson


type Record = dict[str, Any]
type Records = Iterable[Record]


@dataclass(frozen=True)
class RowParseError:
    path: Path
    line_number: int
    reason: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line_number}: {self.reason}"


type ParseErrorHandler = Callable[[RowParseError], None]
type ByteReadHandler = Callable[[int], None]


def report_parse_error(error: RowParseError) -> None:
    print(error, file=sys.stderr)


def read_jsonl(
    path: Path, *, on_error: ParseErrorHandler = report_parse_error, exclude: Path | None = None,
    on_read: ByteReadHandler | None = None,
) -> Iterator[Record]:
    for file in input_files(path, exclude):
        with file.open("rb") as lines:
            source = lines if on_read is None else _track_bytes(lines, on_read)
            yield from parse_jsonl_lines(enumerate(source, 1), file, on_error)


def _track_bytes(lines: Iterable[bytes], on_read: ByteReadHandler) -> Iterator[bytes]:
    for line in lines:
        on_read(len(line))
        yield line


def input_files(path: Path, exclude: Path | None) -> Iterator[Path]:
    if not path.is_dir():
        yield path
        return

    excluded = exclude.resolve() if exclude is not None else None
    for file in sorted(path.iterdir()):
        if file.suffix.lower() == ".jsonl" and file.is_file():
            if excluded is None or file.resolve() != excluded:
                yield file


def parse_jsonl_lines(
    lines: Iterable[tuple[int, bytes]], path: Path, on_error: ParseErrorHandler,
) -> Iterator[Record]:
    for line_number, line in lines:
        if line.isspace():
            continue
        try:
            record = orjson.loads(line)
        except orjson.JSONDecodeError as exc:
            on_error(RowParseError(path, line_number, f"invalid JSON: {exc}"))
            continue
        if not isinstance(record, dict):
            on_error(RowParseError(path, line_number, "expected a JSON object"))
            continue
        yield record


def save_jsonl(records: Records, path: Path) -> None:
    save_jsonl_chunks(map(encode_jsonl_record, records), path)


def save_jsonl_chunks(chunks: Iterable[bytes], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="wb", dir=path.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.writelines(chunks)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_jsonl(records: Records, stream: BinaryIO) -> None:
    stream.writelines(encode_jsonl_record(record) for record in records)


def encode_jsonl_record(record: Record) -> bytes:
    options = orjson.OPT_APPEND_NEWLINE | orjson.OPT_NON_STR_KEYS
    return orjson.dumps(record, option=options)
