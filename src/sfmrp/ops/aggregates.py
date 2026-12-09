from collections.abc import Callable, Iterable, Iterator
from itertools import batched
from pickle import HIGHEST_PROTOCOL, dump, load
from tempfile import SpooledTemporaryFile
from typing import Any, BinaryIO

def apply_to_replayed_columns(
    rows: Iterable[tuple[Any, ...]], *, names: tuple[str, ...], operation: Callable[..., Any],
) -> Any:
    with SpooledTemporaryFile(max_size=1024 * 1024) as replay:
        count = 0
        for batch in batched(rows, 1024):
            dump(batch, replay, protocol=HIGHEST_PROTOCOL)
            count += len(batch)
        end = replay.tell()
        return operation({
            name: _ReplayColumn(replay, count, end, index) for index, name in enumerate(names)
        })


class _ReplayColumn:
    def __init__(self, replay: BinaryIO, count: int, end: int, index: int) -> None:
        self.replay = replay
        self.count = count
        self.end = end
        self.index = index

    def __len__(self) -> int:
        return self.count

    def __iter__(self) -> Iterator[Any]:
        return _SizedIterator(self._read(), self.count)

    def _read(self) -> Iterator[Any]:
        offset = 0
        while offset < self.end:
            self.replay.seek(offset)
            batch = load(self.replay)
            offset = self.replay.tell()
            yield from (row[self.index] for row in batch)


class _SizedIterator(Iterator[Any]):
    def __init__(self, values: Iterator[Any], count: int) -> None:
        self.values = values
        self.remaining = count

    def __len__(self) -> int:
        return self.remaining

    def __next__(self) -> Any:
        value = next(self.values)
        self.remaining -= 1
        return value
