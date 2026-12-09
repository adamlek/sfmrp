import argparse
import sys
from collections import deque
from collections.abc import Iterable
from contextlib import closing, nullcontext
from pathlib import Path

from sfmrp.check import check_spec, format_report
from sfmrp.config import Pairs, Spec, parse_spec
from sfmrp.config.yaml_values import load_yaml
from sfmrp.pipeline import Records, encode_jsonl_record, run
from sfmrp.pipeline.jsonl import report_parse_error, save_jsonl_chunks
from sfmrp.pipeline.parallel import ParallelRunError, run_parallel

from .arguments import Sampler, parse_cli
from .progress import show_progress


def main() -> None:
    parser, args, sampler = parse_cli()
    input_argument = args.input

    if not args.check and _is_data_input(input_argument):
        datafile = args.input_override or input_argument
        if datafile is None:
            parser.error("provide a pipeline YAML file or a JSONL input file or folder")
        _run(parser, args, Spec(datafile, ()), None, Path.cwd(), sampler)
        return

    if input_argument is None:
        parser.error("--check requires a pipeline YAML file")

    try:
        document = load_yaml(input_argument)
        spec = parse_spec(document, input_argument.parent, input_path=args.input_override)
    except Exception as exc:
        parser.exit(1, f"{input_argument}: {type(exc).__name__}: {exc}\n")

    if args.check:
        result = check_spec(spec, args.sample, output=args.output, on_parse_error=report_parse_error)
        print("\n".join(format_report(spec, result)))
        sys.exit(0 if result.ok else 1)

    _run(parser, args, spec, document, input_argument.parent, sampler)


def _is_data_input(path: Path | None) -> bool:
    return path is None or path.suffix.lower() == ".jsonl" or path.is_dir()


def write_output(records: Records, output: Path | None) -> None:
    _write_chunks(map(encode_jsonl_record, records), output)


def _run(
    parser: argparse.ArgumentParser, args: argparse.Namespace,
    spec: Spec, document: Pairs | None, base_dir: Path, sampler: Sampler | None,
) -> None:
    output = spec.output_path(args.output)
    progress_context = nullcontext() if args.quiet else show_progress(spec.datafile, output, sys.stderr)
    summary = b""
    try:
        with progress_context as progress:
            on_read = progress.advance if progress is not None else None
            on_error = progress.report_error if progress is not None else report_parse_error
            if args.jobs > 1 and sampler is None:
                chunks = run_parallel(
                    spec, document, base_dir, jobs=args.jobs, batch_size=args.batch_size,
                    output=args.output, on_read=on_read, on_error=on_error,
                )
            else:
                records = run(spec, output=args.output, on_read=on_read, on_error=on_error)
                if sampler is not None:
                    records = sampler(records)
                chunks = (encode_jsonl_record(record) for record in records)
            with closing(chunks):
                if output is None and spec.steps and spec.steps[-1].kind == "stats":
                    summary = b"".join(chunks)
                else:
                    _write_chunks(chunks, output)
        if summary:
            sys.stdout.buffer.write(summary)
    except ParallelRunError as exc:
        parser.exit(1, f"{exc}\n")
    except Exception as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")


def _write_chunks(chunks: Iterable[bytes], output: Path | None) -> None:
    if output is None:
        deque(chunks, maxlen=0)
    else:
        save_jsonl_chunks(chunks, output)
