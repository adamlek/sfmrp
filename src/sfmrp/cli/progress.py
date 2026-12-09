import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import monotonic
from typing import TextIO

from sfmrp.pipeline.jsonl import RowParseError, input_files


@contextmanager
def show_progress(
    source: Path, output: Path | None, stderr: TextIO,
) -> Iterator[RunProgress | None]:
    if not stderr.isatty() or os.environ.get("TERM") == "dumb":
        yield None
        return

    progress = RunProgress(stderr, _input_size(source, output))
    progress.draw()
    try:
        yield progress
    finally:
        progress.clear()


class RunProgress:
    def __init__(self, stream: TextIO, total: int | None):
        self.stream = stream
        self.total = total
        self.bytes_read = 0
        self.started = monotonic()
        self.next_update = self.started
        self.visible = False
        self.color = "NO_COLOR" not in os.environ
        try:
            "━╺─".encode(stream.encoding or "ascii")
            self.track = ("━", "╺", "─")
        except UnicodeEncodeError:
            self.track = ("=", ">", "-")

    def advance(self, byte_count: int) -> None:
        self.bytes_read += byte_count
        if self.bytes_read == self.total or monotonic() >= self.next_update:
            self.draw()

    def clear(self) -> None:
        if self.visible:
            self.stream.write("\r\x1b[2K")
            self.stream.flush()
            self.visible = False

    def draw(self) -> None:
        now = monotonic()
        self.next_update = now + 0.1
        self.clear()
        status = f"{now - self.started:.2f}s"
        self.stream.write(self._line(status))
        self.stream.flush()
        self.visible = True

    def report_error(self, error: RowParseError) -> None:
        self.clear()
        print(error, file=self.stream)

    def _line(self, status: str) -> str:
        try:
            columns = os.get_terminal_size(self.stream.fileno()).columns or 80
        except OSError:
            columns = 80
        prefix = "  sfmrp  "
        if self.total is None or self.bytes_read > self.total:
            return f"{prefix}{self.bytes_read:,} B read  {status}"[:columns - 1]

        fraction = self.bytes_read / self.total if self.total else 0
        percent = f"{int(fraction * 100):3d}% input"
        suffix = f"  {percent}  {status}"
        width = min(20, columns - len(prefix) - len(suffix) - 1)
        if width < 4:
            return f"{percent.strip()}  {status}"[:columns - 1]

        filled, tip, empty = self.track
        count = int(width * fraction)
        track = filled * count
        if count < width:
            track += tip + empty * (width - count - 1)
        if self.color:
            track = f"\x1b[36m{track}\x1b[0m"
        return prefix + track + suffix


def _input_size(source: Path, output: Path | None) -> int | None:
    try:
        return sum(file.stat().st_size for file in input_files(source, output))
    except OSError:
        return None
