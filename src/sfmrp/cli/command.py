import sys
from pathlib import Path

from sfmrp.check import check_spec, format_report
from sfmrp.config import format_plan, load_spec
from sfmrp.pipeline import Records, read_jsonl, run, save_jsonl, write_jsonl

from .arguments import parse_cli


def main() -> None:
    parser, args, sampler = parse_cli()
    input_argument = args.input

    if sampler is not None and (input_argument is None or input_argument.suffix.lower() == ".jsonl"):
        datafile = args.input_override or input_argument
        if datafile is None:
            parser.error("--sample requires an input file or pipeline YAML file")
        write_output(sampler(read_jsonl(datafile)), args.output)
        return

    if input_argument is None:
        parser.error("provide a pipeline YAML file or use --sample with --input")

    try:
        spec = load_spec(input_argument, input_path=args.input_override)
    except Exception as exc:
        parser.exit(1, f"{input_argument}: {type(exc).__name__}: {exc}\n")

    if args.check:
        result = check_spec(spec, args.sample)
        print("\n".join(format_report(spec, result)))
        sys.exit(0 if result.ok else 1)

    print("\n".join(format_plan(spec)), file=sys.stderr)
    output = args.output
    if output is None and spec.steps and spec.steps[-1].kind == "write":
        output = spec.output
    records = run(spec)
    write_output(sampler(records) if sampler is not None else records, output)


def write_output(records: Records, output: Path | None) -> None:
    if output is None:
        write_jsonl(records, sys.stdout.buffer)
    else:
        save_jsonl(records, output)
