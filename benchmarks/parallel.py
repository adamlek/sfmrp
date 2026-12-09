import argparse
import os
from collections.abc import Callable
from functools import partial
from pathlib import Path
from platform import python_version
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from .strategies import STRATEGIES, run_parallel, run_serial, run_serial_lines
from .workloads import WORKLOADS, write_input, write_pipeline


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _measure(label: str, produce: Callable[[], str], repeats: int, expected: str | None = None) -> tuple[float, str]:
    elapsed = []
    for _ in range(repeats):
        started = perf_counter()
        observed = produce()
        elapsed.append(perf_counter() - started)
        if expected is None:
            expected = observed
        if observed != expected:
            raise RuntimeError(f"{label} changed the ordered JSONL output")
    return median(elapsed), observed


def _benchmark(config: Path, args: argparse.Namespace) -> None:
    serial, expected = _measure("serial", partial(run_serial, config), args.repeat)
    print(f"{config.stem}: serial {serial:.3f}s | {args.rows / serial:,.0f} input rows/s", flush=True)
    for batch_size in args.batch_sizes:
        label = f"serial-lines, batch {batch_size}"
        produce = partial(run_serial_lines, config, batch_size)
        elapsed, _ = _measure(label, produce, args.repeat, expected)
        print(f"  {label}: {elapsed:.3f}s | {args.rows / elapsed:,.0f} input rows/s | {serial / elapsed:.2f}x", flush=True)
    for strategy in args.strategies:
        for workers in args.workers:
            for batch_size in args.batch_sizes:
                label = f"{strategy}, {workers} workers, batch {batch_size}"
                produce = partial(run_parallel, config, strategy, workers, batch_size)
                elapsed, _ = _measure(label, produce, args.repeat, expected)
                print(
                    f"  {label}: {elapsed:.3f}s | {args.rows / elapsed:,.0f} input rows/s | {serial / elapsed:.2f}x",
                    flush=True,
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare serial and parallel sfmrp execution on generated JSONL.")
    parser.add_argument("--rows", type=_positive_int, default=20_000, help="input rows per trial")
    parser.add_argument("--repeat", type=_positive_int, default=3, help="trials per configuration")
    parser.add_argument("--workers", type=_positive_int, nargs="+", default=[2, 4], help="worker counts to compare")
    parser.add_argument("--batch-sizes", type=_positive_int, nargs="+", default=[1024], help="batch sizes in rows")
    parser.add_argument("--workload", choices=WORKLOADS, nargs="+", default=list(WORKLOADS), help="pipeline workloads")
    parser.add_argument("--strategies", choices=STRATEGIES, nargs="+", default=list(STRATEGIES), help="parallel modes")
    args = parser.parse_args()

    print(f"Python {python_version()}, {os.process_cpu_count()} available logical CPUs", flush=True)
    print(f"{args.rows:,} rows per run, median of {args.repeat} trials including pool startup", flush=True)
    with TemporaryDirectory(prefix="sfmrp-benchmark-") as directory:
        root = Path(directory)
        write_input(root / "rows.jsonl", args.rows)
        for workload in args.workload:
            config = root / f"{workload}.yaml"
            write_pipeline(config, WORKLOADS[workload])
            _benchmark(config, args)


if __name__ == "__main__":
    main()
