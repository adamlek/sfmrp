# Pipeline API reference

A pipeline is a YAML mapping. It reads JSON Lines records and applies its
steps in order. Each nonblank input line must contain one JSON object.

- [Pipeline](#pipeline)
- [Expression types and scope](#expression-types-and-scope)
- [`filter`](#filter)
- [`map`](#map)
- [`sort`](#sort)
- [`reduce`](#reduce)
- [`stats`](#stats)
- [`write`](#write)
- [CLI](#cli)

## Pipeline

**Signature**

```text
Pipeline(input: Path, steps: list[Step], output?: Path,
         functions?: dict[str, DottedPath], write?: WriteSpec)
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `input` | Path | Unless supplied by the CLI | JSONL file or folder of JSONL files. `--input` takes precedence. |
| `steps` | List of steps | Unless top-level `write` is set | Steps run in the listed order. An empty list passes the input records through. |
| `output` | Path | No | Destination for a pipeline that ends in `write`. `--output` takes precedence. |
| `functions` | Mapping of name to dotted Python path | No | Importable Python callables exposed by name in expressions. |
| `write` | `WriteSpec` | No | Final field selection. Declare it either at the top level or as the last item in `steps`. |

A step is a mapping with one key. The key must be `filter`, `map`,
`sort`, `reduce`, `stats`, or `write`. YAML paths resolve relative to the configuration
file. CLI paths resolve relative to the working directory. The CLI saves
records when given a file destination. Without a destination, it prints
the result of a final `stats` step to standard output.

A folder reads its immediate `.jsonl` files in filename order. File
extension matching is case-insensitive. A file chosen as the output
destination is excluded from folder input. An empty folder produces
an empty input stream.

For example, the `filter` signature describes a step written as
`- filter: {where: "reading >= 10"}` in YAML.

**Errors**

Unknown keys, duplicate configuration keys, invalid argument types,
and misplaced or duplicate `write` steps fail during configuration
loading. Invalid expressions fail to compile or raise an error when
evaluated. Use `--check` to validate the input, steps, and output encoding
before writing a result file.

Malformed JSON and non-object input rows are reported on standard error
with their filename and physical line number. The reader skips those
rows and continues through the remaining input. `--check` returns a
failure status if it encounters any malformed rows.

## Expression types and scope

| Type or name | Definition |
| --- | --- |
| `Expr` | A YAML string containing a Python expression. Quote values such as `"True"` or `"1"` so YAML supplies a string. |
| `Selection` | A list of field names or a mapping of expression names to field selectors. |
| `row` | The current row's fields, or the selected bindings if the step has `select`. Use dictionary access for field names with spaces or name collisions. |
| `accum` | State in `stats.update` and `stats.finish`. With `by`, it belongs to the current group. |

Expressions can use Python built-ins and any names supplied by
`functions`, for example `average: statistics.mean`. Run only
configurations and functions you trust.

### `select`

`filter`, `map`, `sort`, `reduce`, and `stats` accept `select`. Where optional,
omitting it makes all row fields available. A list such as `[reading, samples]` binds fields under
their existing names. A mapping gives each selected value a name in the
expression. An empty list binds no fields.

Every selected field must exist on each row processed by the step.
Binding names must be distinct Python identifiers that avoid built-ins,
configured functions, and reserved names such as `row`.

### Nested fields

| Selector | Behavior |
| --- | --- |
| `select: [cool_key]` or `select: {label: cool_key}` | Use a matching top-level key if present. Otherwise, search nested objects and arrays for the exact key, then for a similar name. Without `select`, a bare `cool_key` expression uses the same lookup. |
| `select: {cool_key: 0.1.2.3.cool_key}` | Walk the path from the current row. A numeric segment is a zero-based list index when the current value is a list and a string key when it is an object. A literal top-level key with the same spelling takes precedence. |
| `select: {cool_key: [data, 0, "cool.key"]}` | Walk explicit path segments. Use this form when a key contains a dot or when a literal top-level key would shadow the dotted path. |

For duplicate exact keys, a normal run chooses the shallowest match.
For fuzzy matches, it ignores case and separators and chooses the highest
similarity score first. Remaining ties use the shortest path, then path
order by key name or array index.
`--check` reports ambiguous exact matches and fuzzy scores within 0.05 of
the best score so you can choose a path explicitly.

Fuzzy lookup requires a similarity score of at least 0.75. If the
requested field or path cannot be resolved, the step reports an error.
A matched JSON `null` is a valid value. Within an explicit `select`
scope, expressions use the bound names and can access their contents
through normal Python indexing.

## `filter`

**Signature**

```text
filter(where: Expr, select?: Selection) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `where` | Expression | Yes | Predicate evaluated once per input row. |
| `select` | Selection | No | Bindings available to the predicate. |

**Result**

Emits each row whose predicate is truthy. Emits the original fields in
input order.

**Errors**

A missing `where` or invalid `select` fails configuration loading.
An unavailable field or a failing predicate raises an evaluation error.

**Example**

```yaml
- filter:
    select: [active, reading]
    where: active is True and reading >= 10
```

## `map`

**Signatures**

```text
map(apply: Expr, into: FieldName, select?: Selection) -> stream[Record]
map(apply: dict[FieldName, Expr], select?: Selection) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `apply` | Expression or nonempty mapping | Yes | A single computation or one expression per output field. |
| `into` | Field name | For a single expression | Field that receives the result. A named `apply` mapping supplies its own destinations. |
| `select` | Selection | No | Bindings available to all expressions in `apply`. |

**Result**

Emits one row per input row. Computed fields are added or replaced and
other fields pass through. All expressions in a mapping read the same
input row. Use a later step for calculations that depend on the new fields.

**Errors**

A single expression requires `into`. A named `apply` mapping rejects
`into`, duplicate output names, and an empty mapping.

**Example**

```yaml
- map:
    select: [reading, samples]
    apply:
      doubled: reading * 2
      sample_count: len(samples)
- map:
    apply: sample_count > 0
    into: has_samples
```

## `sort`

**Signature**

```text
sort(by: Expr, order?: "asc" | "desc", take?: int,
     select?: Selection) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `by` | Expression | Yes | Sort key evaluated for each ranked row. |
| `order` | `asc` or `desc` | No | Ascending by default. Use `desc` for the highest keys first. |
| `take` | Non-negative integer | No | Emit up to this many sorted records. Zero emits no records. |
| `select` | Selection | No | Bindings available to the sort key. |

**Result**

Emits the original records in sorted order. Equal keys keep their input
order. A full sort buffers all rows that reach the step. With `take`, the
sort scans the stream and retains up to the requested number of rows.

**Errors**

An invalid `order` or `take` fails configuration loading. Sort keys must
be comparable, for example all numbers or all strings.

**Example**

```yaml
- sort:
    by: reading
    order: desc
    take: 2
```

## `reduce`

**Signature**

```text
reduce(select: Selection, apply: FunctionName, into: FieldName) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `select` | Selection | Yes | Selects one or more fields from each row. |
| `apply` | Function name | Yes | Names a built-in or configured function that accepts an iterable. |
| `into` | Field name | Yes | Field in the current row that receives the result. |

**Result**

Emits one row per input row with the result in `into`. A single selected
array supplies its elements. Multiple selected fields supply one value
per field in selection order. A single scalar supplies one value.

**Example**

```yaml
- reduce:
    select: [readings]
    apply: sum
    into: row_total
```

## `stats`

**Signatures**

```text
stats(apply: FunctionName | Expr, into: FieldName, select?: Selection) -> stream[Record]
stats(apply: dict[FieldName, FunctionName | Expr], select?: Selection) -> stream[Record]
stats(accum: YamlValue | Expr, update: Expr, into: FieldName,
       select?: Selection, by?: Expr, finish?: Expr) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `apply` | Expression, function name, or mapping of output names to either | In the field form | Each expression sees a field name as an iterable of its values across the rows. A bare function name receives the one field supplied by `select`. |
| `accum` | YAML value or expression | In the accumulator form | Starting value for each accumulator. Strings are Python expressions evaluated with built-ins and configured functions. To seed a literal string, use a Python string expression such as `"'start'"`. |
| `update` | Expression | In the accumulator form | Computes the next value of `accum` from its current value and the current row. |
| `into` | Field name | With scalar `apply` or with `update` | Field that receives the result. In the mapping form, the mapping keys name the output fields. |
| `select` | Selection | With a bare function name | Optionally binds aliases for `apply` expressions or row fields for `by` and `update`. |
| `by` | Expression | No | Computes a hashable group key for each row in the accumulator form. Each key gets its own accumulator. |
| `finish` | Expression | No | Converts the final `accum` to the output value in the accumulator form. It runs once per accumulator and can use built-ins and configured functions. |

**Result**

Emits one record. When `stats` is the final step and no output file is
specified, the CLI prints that record as JSONL. In `apply` expressions,
a field name refers to its values in input order. For example,
`len(reading)` counts the rows that reach the step, and an expression
can also combine fields using `zip(reading, weight)`. The mapping form
puts each result in its corresponding output field.

sfmrp resolves the referenced fields on each row, using the usual nested
lookup rules or explicit `select` aliases. It reads the upstream rows
once and buffers values in memory or a temporary file when replay is needed.
Buffered values must be picklable. Each function determines its behavior
for empty input. For example, `sum` returns zero and `statistics.mean` raises
an error.

With `by`, the result is a mapping of
group keys to values. Use keys that can be encoded as JSON object keys
when writing the result. An ungrouped accumulator with empty input emits the starting value
after any `finish` expression. Empty grouped input emits an empty mapping.
The expression that initializes `accum` and the `finish` expression have
no row fields in scope.

**Errors**

An unhashable result from `by` fails during grouping. A grouping key or
final value that cannot be encoded as JSON fails when writing or checking
the output.

**Examples**

```yaml
- stats:
    apply: sum(reading)
    into: total_reading
```

```yaml
- stats:
    apply:
      total_reading: sum(reading)
      max_reading: max(reading)
      count: len(reading)
```

```yaml
- stats:
    select: [device, reading]
    by: device
    accum: 0
    update: accum + reading
    finish: round(accum, 2)
    into: total_by_device
```

## `write`

**Signatures**

```text
WriteSpec = FieldName | list[FieldName] | {fields: Fields, steps?: list[Step]}
Fields    = FieldName | list[FieldName] | dict[FieldName, Expr]

write(spec: WriteSpec) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `fields` | Field name, list of fields, or mapping | In the mapping form | Selects existing fields or names and computes output fields. |
| `steps` | List of `filter`, `map`, `sort`, `reduce`, or `stats` operations | No | Runs before the final field selection. |

**Result**

Emits one record per row reaching the field selection. Output records
contain only the requested fields. Computed fields read the same input
row. The CLI saves records to `--output` or the YAML `output` path,
in that order.

Field names in the shorthand form use the same automatic and dotted-path
lookup as `select`. Use a `fields` mapping to choose a different output name.

**Errors**

Duplicate field names fail configuration loading. Selecting a field
absent from an output row fails when that row is processed.

**Examples**

```yaml
- write: [device, reading]
```

```yaml
input: readings.jsonl
output: out/active-readings.jsonl
write:
  steps:
    - filter:
        where: active is True
  fields:
    sensor_id: device
    value: reading
```

## CLI

```text
sfmrp pipeline.yaml [-i PATH] [-o PATH] [--jobs N] [--batch-size N] [--quiet]
                    [--check [--sample N] | --sample MODE SIZE]
sfmrp -i PATH [-o PATH] [--jobs N] [--batch-size N] [--sample MODE SIZE] [--quiet]
```

| Option | Behavior |
| --- | --- |
| `-i PATH`, `--input PATH` | Supply or override the input JSONL file or folder. |
| `-o PATH`, `--output PATH` | Write to a file and override any YAML destination. |
| `-q`, `--quiet` | Hide the progress bar on normal runs. |
| `--jobs N` | Set the number of jobs. The default is 1. Higher values parallelize parsing and leading row operations during normal runs. |
| `--batch-size N` | Set the maximum number of input lines in a parallel batch. The default is 256. |
| `--check` | Validate input, step execution, and output encoding without writing results. |
| `--check --sample N` | Validate using up to the first `N` successfully parsed input records across all files. |
| `--sample head N` | Emit up to the first `N` result records. |
| `--sample head_random N_M` | Select up to `M` rows without replacement from the first `N` result records and emit them in their original order. |

Direct input via `--input` supports optional sampling and saving with `--output`.
Validation and output sampling run serially.
See [usage](usage.md) for CLI setup and
[examples](examples.md) for complete pipelines.
