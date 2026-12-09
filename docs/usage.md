# Usage

Each nonblank line of an input JSON Lines (JSONL) file must contain one JSON
object. A pipeline reads those records in order and writes one JSON object per
output line.

## Install the CLI

From the repository root, install the command with `uv tool install .`.
The project requires Python 3.14 or later. Once installed, `sfmrp` is
available anywhere the uv tool executable directory is on your `PATH`.
When working in the checkout, use `uv run sfmrp` to run the local version.

## Run a pipeline

| Command | Result |
| --- | --- |
| `sfmrp pipelines/orders.yaml` | Writes JSONL to standard output. The execution plan goes to standard error. |
| `sfmrp pipelines/orders.yaml -i data/other.jsonl` | Reads the specified JSONL file, overriding the configuration's `input` if present. |
| `sfmrp pipelines/orders.yaml -o out/orders.jsonl` | Writes to a temporary file and replaces the destination after the pipeline succeeds. |
| `sfmrp pipelines/orders.yaml --check` | Validates the pipeline against all input records and reports field types, counts, and errors. |
| `sfmrp pipelines/orders.yaml --check --sample 20` | Checks up to the first 20 records. |

A pipeline without a `write` step prints its final records to standard
output by default. A pipeline with a `write` step uses its YAML `output`
path when specified. Use `-o` to choose a file in either case.

`--check` runs the configured expressions and functions, then checks that
the results can be encoded as JSONL. It reports input errors, the step that
failed, or an output encoding error. It creates no output file. Type
summaries use up to the first 100 rows that reach each stage, even when
validation runs on the full input. Run only configurations you trust.

## Sample records

| Command | Result |
| --- | --- |
| `sfmrp --input data/orders.jsonl --sample head 10` | Writes the first 10 records from the file. |
| `sfmrp data/orders.jsonl --sample head_random 10000_1000` | Randomly selects up to 1,000 records from the first 10,000 records. |
| `sfmrp pipelines/orders.yaml --sample head 10 -o out/sample.jsonl` | Writes the first 10 records produced by the final pipeline step. |

Both modes write records in source order. `head_random N_M` selects without
replacement and returns all available records from the prefix if it contains
fewer than M. Counts must be non-negative integers. Blank lines in a JSONL
file do not count as records.

`head` and `head_random N_M` with M at least N stream rows as they arrive.
For smaller random samples, the sampler scans the prefix once and buffers
up to M records.

Sampling a file writes to standard output by default. Sampling a pipeline
uses the same destination rules as a regular run. A pipeline may read more
input records than it emits in the sample. For example, a filter may skip
input records and a reduction may read the entire input before producing
its result.

`--check --sample N` reads up to N input records before the pipeline steps.
The `head` and `head_random` modes apply when writing sampled output.

## Configuration

| Top-level key | Purpose |
| --- | --- |
| `input` | Path to the input JSONL file. Use `-i` or `--input` to supply or override it. |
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

`filter`, `map`, and `reduce` accept an optional `select`. A list binds fields
under their existing names. A mapping binds names to input fields, for example
`select: {label: "display name"}`. Within the step, both bare field names and
`row` refer to the selected bindings. Each selected field must exist on each
row that reaches the step. With `select` omitted, expressions can use the
whole row. Selection defines expression inputs. Filters and maps still
pass through the original fields unless a map replaces one.

See the [pipeline API reference](api_ref.md) for step signatures and arguments.

## Run from Python

From the repository root, run `uv run python` and enter the
following. `run` provides an iterable of output records. Iterate over it
directly or pass it to `write_jsonl` or `save_jsonl`.

```python
from pathlib import Path
import sys

from sfmrp.config import load_spec
from sfmrp.pipeline import run, write_jsonl

spec = load_spec(Path("pipelines/orders.yaml"))
write_jsonl(run(spec), sys.stdout.buffer)
```

See the [examples](examples.md) for a complete pipeline or the [recipes](recipes.md) for individual operations. See the [implementation notes](implementation.md) for details on loading, execution, and sampling.
