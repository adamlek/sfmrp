# Usage

A pipeline reads JSON Lines (JSONL) from a file or a folder and writes
one JSON object per output line.

## Install the CLI

From the repository root, install the command with `uv tool install .`.
The project requires Python 3.14 or later. Once installed, `sfmrp` is
available anywhere the uv tool executable directory is on your `PATH`.
When working in the checkout, use `uv run sfmrp` to run the local version.

## Run a pipeline

| Command | Result |
| --- | --- |
| `sfmrp examples/pipelines/orders.yaml` | Prints the final `stats` result as JSONL and reports errors on standard error. |
| `sfmrp examples/pipelines/orders.yaml -i path/to/orders.jsonl` | Reads the specified JSONL file, overriding the configuration's `input` if present. |
| `sfmrp examples/pipelines/orders.yaml -o examples/out/orders.jsonl` | Writes to a temporary file and replaces the destination after the pipeline succeeds. |
| `sfmrp examples/pipelines/orders.yaml --check` | Validates the pipeline against all input records and reports field types, counts, and errors. |
| `sfmrp examples/pipelines/orders.yaml --check --sample 20` | Checks up to the first 20 records. |

Use `-o` to save results to a file. A pipeline with a `write` step can
also set its destination with the YAML `output` key. With no destination,
a final `stats` step prints its result as JSONL on standard output.
Other runs without a destination process the input and discard the results.

The progress bar shows the share of input bytes read and the elapsed time.
A sample can finish before reading the whole input, and operations such as
sorting can continue after the bar reaches 100%. The bar updates in place
on an interactive terminal and clears when the run finishes. Use `-q`
or `--quiet` to hide the bar entirely. Use `--check` to see the pipeline
steps and validation details.

## Run with parallel workers

```sh
sfmrp examples/pipelines/orders.yaml --jobs 4
```

`--jobs N` runs JSONL parsing and leading row operations in worker
processes. The default is one job. Workers take up to 256 lines per
batch by default. Use `--batch-size N` to tune that limit for your data.
sfmrp emits results in input order and reports malformed input with
its file and line number.

Sorting, reductions, and steps after them run in the main process.
`--check` and output sampling use serial execution so they keep their
usual validation and read limits. Parallel execution suits row
expressions whose results depend only on their inputs. Values passed
from workers to later steps must be picklable.

`--check` runs the configured expressions and functions, then checks that
the results can be encoded as JSONL. It creates no output file. Type
summaries use up to the first 100 rows that reach each stage, even when
validation runs on the full input. Run only configurations you trust.

## Read a folder

Set `input: path/to/folder` in YAML or pass the folder with `-i`. sfmrp
reads the immediate `.jsonl` files in filename order, treating uppercase
and lowercase extensions alike. It skips subfolders and the selected
output file. To read a folder directly, run `sfmrp -i path/to/folder`.

When a nonblank line contains invalid JSON or a value other than an
object, sfmrp reports its file, line number, and reason to standard error.
It skips that line and continues reading. `--check` reports
the number of skipped rows and exits with
status 1 if it encounters any.

## Sample records

| Command | Result |
| --- | --- |
| `sfmrp --input examples/data/orders.jsonl --sample head 10 -o examples/out/sample.jsonl` | Writes the first 10 records from the file. |
| `sfmrp examples/data/orders.jsonl --sample head_random 10000_1000 -o examples/out/sample.jsonl` | Writes up to 1,000 randomly selected records from the first 10,000 records. |
| `sfmrp examples/pipelines/orders.yaml --sample head 10 -o examples/out/sample.jsonl` | Writes the first 10 records produced by the final pipeline step. |

Both modes write records in source order. `head_random N_M` selects without
replacement and returns all available records from the prefix if it contains
fewer than M. Counts must be non-negative integers. Blank lines in a JSONL
file do not count as records.

`head` and `head_random N_M` with M at least N stream rows as they arrive.
For smaller random samples, the sampler scans the prefix once and buffers
up to M records.

Set a destination to save sampled records. Sampling a pipeline uses the
same destination rules as a regular run. A pipeline may read more
input records than it emits in the sample. For example, a filter may skip
input records and a reduction may read the entire input before producing
its result.

`--check --sample N` validates up to N successfully parsed input records
before the pipeline steps.
The `head` and `head_random` modes apply when writing sampled output.

## Configuration

| Top-level key | Purpose |
| --- | --- |
| `input` | Path to a JSONL file or folder. Use `-i` or `--input` to supply or override it. |
| `steps` | Ordered list of operations. It can be omitted when a top-level `write` supplies the only step. |
| `output` | Optional path for the output JSONL file when the pipeline has a `write` step. The CLI's `-o` takes precedence. |
| `functions` | Optional aliases for importable Python callables. |
| `write` | Optional shortcut for a final field selection or final operations and selection. |

YAML input and output paths resolve relative to the YAML file. Paths passed
with `-i` or `-o` resolve relative to the current working directory.

## Expressions and fields

Expressions are Python strings. Refer to a field by name, such as `reading`,
or use `row["display name"]` for keys with spaces or keys that collide with
built-ins, function aliases, or context names. Built-ins like `len` and `round`
are available directly. Use YAML quotes when an expression could be parsed
as another YAML type, such as `"1"` for a constant expression.

`filter`, `map`, `sort`, `reduce`, and `stats` accept `select`. Lists bind fields
by name and mappings can bind names to paths, for example
`select: {first_sample: samples.0}`. A bare field name looks for a top-level
key, then an exact nested key, then a similar key. Selection
defines expression inputs. Filters and maps still pass through the
original fields unless a map replaces one. `reduce` combines values within
each row. `stats` aggregates the rows that reach it.

See the [pipeline API reference](api_ref.md#nested-fields) for exact and fuzzy
lookup, path syntax, and ambiguity handling.

## Run from Python

From the repository root, run `uv run python` and enter the
following. `run` provides an iterable of output records. Iterate over it
directly or pass it to `write_jsonl` or `save_jsonl`.

```python
from pathlib import Path
import sys

from sfmrp.config import load_spec
from sfmrp.pipeline import run, write_jsonl

spec = load_spec(Path("examples/pipelines/orders.yaml"))
write_jsonl(run(spec), sys.stdout.buffer)
```

See the [examples](examples.md) for a complete pipeline or the [recipes](recipes.md) for individual operations. See the [implementation notes](implementation.md) for details on loading, execution, and sampling.
