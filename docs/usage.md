# Usage

Each nonblank line of an input JSON Lines (JSONL) file must contain one JSON
object. A pipeline reads those records in order and writes one JSON object per
output line.

## Run a pipeline

From the repository root, use `uv` with Python 3.14 or later. Run `uv sync` to
set up the environment.

| Command | Result |
| --- | --- |
| `uv run python src/main.py pipelines/orders.yaml` | Writes JSONL to standard output unless the configuration specifies `output`. The execution plan goes to standard error. |
| `uv run python src/main.py pipelines/orders.yaml -o out/orders.jsonl` | Writes to a temporary file and replaces the destination after the pipeline succeeds. |
| `uv run python src/main.py pipelines/orders.yaml --check` | Validates the pipeline against all input records and reports field types, counts, and errors. |
| `uv run python src/main.py pipelines/orders.yaml --check --sample 20` | Checks up to the first 20 records. |

`--check` runs the configured expressions and functions, then checks that
the results can be encoded as JSONL. It reports input errors, the step that
failed, or an output encoding error. It creates no output file. Type
summaries use up to the first 100 rows that reach each stage, even when
validation runs on the full input. Run only configurations you trust.

## Configuration

| Top-level key | Purpose |
| --- | --- |
| `input` | Required path to the input JSONL file. |
| `steps` | Ordered list of operations. It can be omitted when a top-level `write` supplies the only step. |
| `output` | Optional path for the output JSONL file. The CLI's `-o` takes precedence. |
| `functions` | Optional aliases for importable Python callables. |
| `write` | Optional shortcut for a final field selection or final operations and selection. |

YAML input and output paths resolve relative to the YAML file. Command-line
paths, including the path passed to `-o`, resolve relative to the current
working directory.

## Expressions and fields

Expressions are Python strings. Refer to a field by name, such as `reading`,
or use `row["display name"]` for keys with spaces or keys that collide with
built-ins, function aliases, or context names. Built-ins like `len` and `round`
are available directly. Use YAML quotes when an expression could be parsed
as another YAML type, such as `"1"` for a constant expression.

## Run from Python

From the repository root, run `PYTHONPATH=src uv run python` and enter the
following. `run` provides an iterable of output records. Iterate over it
directly or pass it to `write_jsonl` or `save_jsonl`.

```python
from pathlib import Path
import sys

from config import load_spec
from pipeline import run, write_jsonl

spec = load_spec(Path("pipelines/orders.yaml"))
write_jsonl(run(spec), sys.stdout.buffer)
```

See the [examples](examples.md) for a complete pipeline or the [recipes](recipes.md) for individual operations.
