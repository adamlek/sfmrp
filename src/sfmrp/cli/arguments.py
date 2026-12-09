import argparse
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from sfmrp.pipeline.jsonl import Records
from sfmrp.sampling import head, head_random

type Sampler = Callable[[Records], Records]

_DEFAULT_BATCH_SIZE = 256


def parse_cli() -> tuple[argparse.ArgumentParser, argparse.Namespace, Sampler | None]:
    check_parser = argparse.ArgumentParser(add_help=False)
    check_parser.add_argument("--check", action="store_true")
    mode, _ = check_parser.parse_known_args()
    parser = make_parser(mode.check)
    args = parser.parse_args()
    try:
        sampler = parse_sampler(args.sample) if not args.check and args.sample is not None else None
    except ValueError as exc:
        parser.error(f"--sample: {exc}")
    return parser, args, sampler


def make_parser(check_mode: bool) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a YAML pipeline or read JSONL input.")
    parser.add_argument("input", type=Path, nargs="?", help="pipeline YAML file, JSONL file, or folder")
    parser.add_argument(
        "-i",
        "--input",
        dest="input_override",
        type=Path,
        metavar="PATH",
        help="read JSONL from this file or folder, overriding the YAML input path",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        metavar="PATH",
        help="write to this JSONL file, overriding the YAML output path",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate the pipeline against the input without writing output",
    )
    parser.add_argument(
        "--jobs", type=parse_positive_count, default=1, metavar="N",
        help="use N processes for JSONL parsing and leading row steps (default: 1)",
    )
    parser.add_argument(
        "--batch-size", type=parse_positive_count, default=_DEFAULT_BATCH_SIZE, metavar="N",
        help=f"maximum lines per parallel batch (default: {_DEFAULT_BATCH_SIZE})",
    )
    if check_mode:
        parser.add_argument(
            "--sample", type=parse_count, metavar="N",
            help="validate only the first N input records",
        )
    else:
        parser.add_argument(
            "-q", "--quiet", action="store_true",
            help="hide the progress bar",
        )
        parser.add_argument(
            "--sample", nargs=2, metavar=("MODE", "SIZE"),
            help="use 'head N' or 'head_random N_M'; with --check, use N to limit input",
        )
    return parser


def parse_count(value: str) -> int:
    count = int(value)
    if not 0 <= count <= sys.maxsize:
        raise ValueError(f"expected a record count between 0 and {sys.maxsize}")
    return count


def parse_positive_count(value: str) -> int:
    count = int(value)
    if not 1 <= count <= sys.maxsize:
        raise argparse.ArgumentTypeError(f"expected a count between 1 and {sys.maxsize}")
    return count


def parse_sampler(args: list[str]) -> Sampler:
    match args:
        case ["head", size] if re.fullmatch(r"[0-9]+", size):
            return partial(head, size=parse_count(size))
        case ["head_random", sizes] if re.fullmatch(r"[0-9]+_[0-9]+", sizes):
            head_size, sample_size = map(parse_count, sizes.split("_"))
            return partial(head_random, head_size=head_size, sample_size=sample_size)
        case _:
            raise ValueError("expected 'head N' or 'head_random N_M' with non-negative counts")
