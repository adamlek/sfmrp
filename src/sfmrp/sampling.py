from collections import deque
from collections.abc import Iterable, Iterator
from itertools import islice
from math import exp, expm1, inf, log, log1p
from random import Random

_SPARSE_SAMPLE_RATIO = 8


def head[Row](rows: Iterable[Row], size: int) -> Iterator[Row]:
    return islice(rows, size)


def head_random[Row](
    rows: Iterable[Row], head_size: int, sample_size: int,
) -> Iterator[Row]:
    if sample_size == 0:
        return
    if sample_size >= head_size:
        yield from head(rows, head_size)
        return

    random = Random()
    prefix = enumerate(head(rows, head_size))
    reservoir = list(islice(prefix, sample_size))

    if head_size >= _SPARSE_SAMPLE_RATIO * sample_size:
        replacements = _sparse_replacements(prefix, head_size - sample_size, sample_size, random)
    else:
        replacements = _dense_replacements(prefix, sample_size, random)
    for slot, entry in replacements:
        reservoir[slot] = entry

    reservoir.sort(key=lambda entry: entry[0])
    yield from (row for _, row in reservoir)


def _dense_replacements[Row](
    rows: Iterator[tuple[int, Row]], size: int, random: Random,
) -> Iterator[tuple[int, tuple[int, Row]]]:
    for entry in rows:
        slot = random.randrange(entry[0] + 1)
        if slot < size:
            yield slot, entry


def _sparse_replacements[Row](
    rows: Iterator[tuple[int, Row]], remaining: int, size: int, random: Random,
) -> Iterator[tuple[int, tuple[int, Row]]]:
    log_weight = 0.0
    while remaining:
        log_weight += log(random.random() or 2**-54) / size

        log_miss = log1p(-exp(log_weight)) if log_weight < -1 else log(-expm1(log_weight))
        gap = log1p(-random.random()) / log_miss if log_miss else inf
        if gap >= remaining:
            deque(rows, maxlen=0)
            return

        skip = int(gap)
        entry = next(islice(rows, skip, skip + 1), None)
        if entry is None:
            return
        yield random.randrange(size), entry
        remaining -= skip + 1
