from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import closing
from itertools import chain, takewhile
from multiprocessing import get_context
from pathlib import Path
from pickle import PicklingError

from sfmrp.config import Pairs, Spec

from .execute import run_pipeline
from .jsonl import ByteReadHandler, ParseErrorHandler, encode_jsonl_record, input_files, report_parse_error
from .worker import BatchResult, LineBatch, initialize_worker, process_batch

_BATCH_BYTES = 1024 * 1024
_ROW_STEPS = {"filter", "map", "reduce", "write"}


class ParallelRunError(Exception):
    pass


def run_parallel(
    spec: Spec, document: Pairs | None, base_dir: Path, *,
    jobs: int, batch_size: int, output: Path | None = None,
    on_read: ByteReadHandler | None = None, on_error: ParseErrorHandler = report_parse_error,
) -> Iterator[bytes]:
    step_count = sum(1 for _ in takewhile(lambda step: step.kind in _ROW_STEPS, spec.steps))
    remaining = spec.steps[step_count:]
    pool = ProcessPoolExecutor(
        max_workers=jobs,
        mp_context=get_context("spawn"),
        initializer=initialize_worker,
        initargs=(document, base_dir, spec.datafile, step_count, not remaining),
    )
    try:
        with closing(_read_batches(spec.datafile, spec.output_path(output), batch_size)) as batches:
            results = pool.map(process_batch, batches, buffersize=2 * jobs)
            reported = _report_results(results, on_read, on_error)
            if remaining:
                records = chain.from_iterable(batch.records for batch in reported)
                yield from map(encode_jsonl_record, run_pipeline(records, remaining))
            else:
                yield from (batch.encoded for batch in reported)
    except BrokenProcessPool as exc:
        raise ParallelRunError(f"parallel worker failed: {exc}") from exc
    finally:
        pool.shutdown(cancel_futures=True)


def _read_batches(path: Path, exclude: Path | None, batch_size: int) -> Iterator[LineBatch]:
    for file in input_files(path, exclude):
        with file.open("rb") as stream:
            lines = []
            size = 0
            start = 1
            for number, line in enumerate(stream, 1):
                lines.append(line)
                size += len(line)
                if len(lines) >= batch_size or size >= _BATCH_BYTES:
                    yield LineBatch(file, start, b"".join(lines))
                    lines.clear()
                    size = 0
                    start = number + 1
            if lines:
                yield LineBatch(file, start, b"".join(lines))


def _report_results(
    results: Iterator[BatchResult], on_read: ByteReadHandler | None, on_error: ParseErrorHandler,
) -> Iterator[BatchResult]:
    try:
        for result in results:
            for error in result.errors:
                on_error(error)
            if on_read is not None and result.failure is None:
                on_read(result.input_bytes)
            yield result
            if result.failure is not None:
                raise ParallelRunError(result.failure)
    except (AttributeError, PicklingError, TypeError) as exc:
        raise ParallelRunError(f"could not transfer data from parallel worker: {exc}") from exc
