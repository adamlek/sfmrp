import argparse
import sys
from pathlib import Path

from check import check_spec, format_report
from config import format_plan, load_spec
from pipeline import run, save_jsonl, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Run filter-map-reduce pipelines defined in YAML.")
    parser.add_argument("config", type=Path, help="pipeline YAML file")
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
        "--sample",
        type=int,
        metavar="N",
        help="limit --check to the first N input records (default: all records)",
    )
    args = parser.parse_args()
    if args.sample is not None and (not args.check or args.sample < 0):
        parser.error("--sample requires --check and a non-negative record count")
    try:
        spec = load_spec(args.config)
    except Exception as exc:
        parser.exit(1, f"{args.config}: {type(exc).__name__}: {exc}\n")

    if args.check:
        result = check_spec(spec, args.sample)
        print("\n".join(format_report(spec, result)))
        sys.exit(0 if result.ok else 1)

    print("\n".join(format_plan(spec)), file=sys.stderr)
    output = args.output if args.output is not None else spec.output
    if output is None:
        write_jsonl(run(spec), sys.stdout.buffer)
    else:
        save_jsonl(run(spec), output)


if __name__ == "__main__":
    main()
