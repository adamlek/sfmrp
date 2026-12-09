from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from hashlib import sha256
from itertools import batched
from multiprocessing import get_context
from pathlib import Path

import orjson

from sfmrp.config import Step, load_spec
from sfmrp.pipeline import Records, encode_jsonl_record, read_jsonl, run, run_pipeline

STRATEGIES = ("threads", "process-records", "process-lines")
_worker_steps: tuple[Step, ...] = ()


def run_serial(config: Path) -> str:
    return _fingerprint(map(encode_jsonl_record, run(load_spec(config))))


def run_serial_lines(config: Path, batch_size: int) -> str:
    spec = load_spec(config)
    return _fingerprint(
        _transform_payload(spec.steps, payload) for payload in _read_line_batches(spec.datafile, batch_size)
    )


def run_parallel(config: Path, strategy: str, workers: int, batch_size: int) -> str:
    spec = load_spec(config)
    if strategy == "threads":
        batches = batched(read_jsonl(spec.datafile), batch_size)
        transform = partial(_transform, spec.steps)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return _fingerprint(pool.map(transform, batches, buffersize=2 * workers))

    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=get_context("spawn"),
        initializer=_initialize_worker,
        initargs=(config,),
    ) as pool:
        if strategy == "process-records":
            batches = batched(read_jsonl(spec.datafile), batch_size)
            return _fingerprint(pool.map(_transform_records, batches, buffersize=2 * workers))
        lines = _read_line_batches(spec.datafile, batch_size)
        return _fingerprint(pool.map(_transform_lines, lines, buffersize=2 * workers))


def _read_line_batches(path: Path, batch_size: int) -> Iterator[bytes]:
    with path.open("rb") as stream:
        yield from (b"".join(lines) for lines in batched(stream, batch_size))


def _initialize_worker(config: Path) -> None:
    global _worker_steps
    _worker_steps = load_spec(config).steps


def _transform_records(records: Records) -> bytes:
    return _transform(_worker_steps, records)


def _transform_lines(payload: bytes) -> bytes:
    return _transform_payload(_worker_steps, payload)


def _transform_payload(steps: tuple[Step, ...], payload: bytes) -> bytes:
    return _transform(steps, map(orjson.loads, payload.splitlines()))


def _transform(steps: tuple[Step, ...], records: Records) -> bytes:
    return b"".join(map(encode_jsonl_record, run_pipeline(records, steps)))


def _fingerprint(chunks: Iterable[bytes]) -> str:
    digest = sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()
