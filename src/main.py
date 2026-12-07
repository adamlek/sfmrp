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
        help="write the resulting records to this JSONL file instead of stdout",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="predict the flow and field types on a data sample instead of running",
    )
    parser.add_argument(
        "--sample",
        type=int,
        default=100,
        metavar="N",
        help="number of records --check samples from the datafile (default: 100)",
    )
    args = parser.parse_args()
    spec = load_spec(args.config)

    if args.check:
        result = check_spec(spec, args.sample)
        print("\n".join(format_report(spec, result)))
        sys.exit(0 if result.ok else 1)

    print("\n".join(format_plan(spec)), file=sys.stderr)
    if args.output is None:
        write_jsonl(run(spec), sys.stdout.buffer)
    else:
        save_jsonl(run(spec), args.output)


if __name__ == "__main__":
    main()
