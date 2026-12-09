# Pipeline API reference

A pipeline is a YAML mapping. It reads JSON Lines records and applies its
steps in order. Each nonblank input line must contain one JSON object.

- [Pipeline](#pipeline)
- [Expression types and scope](#expression-types-and-scope)
- [`filter`](#filter)
- [`map`](#map)
- [`reduce`](#reduce)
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
| `input` | Path | Unless supplied by the CLI | Input JSONL file. `--input` takes precedence. |
| `steps` | List of steps | Unless top-level `write` is set | Steps run in the listed order. An empty list passes the input records through. |
| `output` | Path | No | Destination for a pipeline that ends in `write`. `--output` takes precedence. |
| `functions` | Mapping of name to dotted Python path | No | Importable Python callables exposed by name in expressions. |
| `write` | `WriteSpec` | No | Final field selection. Declare it either at the top level or as the last item in `steps`. |

A step is a mapping with one key. The key must be `filter`, `map`,
`reduce`, or `write`. YAML paths resolve relative to the configuration
file. CLI paths resolve relative to the working directory. With no file
destination, the CLI emits JSONL on standard output.

For example, the `filter` signature describes a step written as
`- filter: {where: "reading >= 10"}` in YAML.

**Errors**

Unknown keys, duplicate configuration keys, invalid argument types,
and misplaced or duplicate `write` steps fail during configuration
loading. Invalid expressions fail to compile or raise an error when
evaluated. Use `--check` to validate the input, steps, and output encoding
before writing a result file.

## Expression types and scope

| Type or name | Definition |
| --- | --- |
| `Expr` | A YAML string containing a Python expression. Quote values such as `"True"` or `"1"` so YAML supplies a string. |
| `Selection` | A list of field names or a mapping of expression names to field selectors. |
| `row` | The current row's fields, or the selected bindings if the step has `select`. Use dictionary access for field names with spaces or name collisions. |
| `accum` | Reduction state in `update` and `finish`. In a grouped reduction it belongs to the current group. |

Expressions can use Python built-ins and any names supplied by
`functions`, for example `average: statistics.mean`. Run only
configurations and functions you trust.

### `select`

`filter`, `map`, and `reduce` accept `select`. Omitting it makes all row
fields available. A list such as `[reading, samples]` binds fields under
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

## `reduce`

**Signature**

```text
reduce(accum: YamlValue | Expr, update: Expr, into: FieldName,
       select?: Selection, by?: Expr, finish?: Expr) -> stream[Record]
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `accum` | YAML value or expression | Yes | Starting value for each accumulator. Strings are Python expressions evaluated with built-ins and configured functions. To seed a literal string, use a Python string expression such as `"'start'"`. |
| `update` | Expression | Yes | Computes the next value of `accum` from its current value and the current row. |
| `into` | Field name | Yes | Field that receives the reduction result. |
| `select` | Selection | No | Row bindings available to `by` and `update`. |
| `by` | Expression | No | Computes a hashable group key for each row. Each key gets its own accumulator. |
| `finish` | Expression | No | Converts the final `accum` to the output value. It runs once per accumulator and can use built-ins and configured functions. |

**Result**

Emits one record under `into`. With `by`, the result is a mapping of
group keys to values. Use keys that can be encoded as JSON object keys
when writing the result. Empty ungrouped input emits the starting value
after any `finish` expression. Empty grouped input emits an empty mapping.
The expression that initializes `accum` and the `finish` expression have
no row fields in scope.

**Errors**

An unhashable result from `by` fails during grouping. A grouping key or
final value that cannot be encoded as JSON fails when writing or checking
the output.

**Example**

```yaml
- reduce:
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
| `steps` | List of `filter`, `map`, or `reduce` operations | No | Runs before the final field selection. |

**Result**

Emits one record per row reaching the field selection. Output records
contain only the requested fields. Computed fields read the same input
row. The CLI writes to `--output`, then falls back to the YAML `output`
path or standard output.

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
sfmrp pipeline.yaml [-i PATH] [-o PATH] [--check [--sample N] | --sample MODE SIZE]
```

| Option | Behavior |
| --- | --- |
| `-i PATH`, `--input PATH` | Supply or override the input JSONL file. |
| `-o PATH`, `--output PATH` | Write to a file and override any YAML destination. |
| `--check` | Validate input, step execution, and output encoding without writing results. |
| `--check --sample N` | Validate using up to the first `N` input records. |
| `--sample head N` | Emit up to the first `N` result records. |
| `--sample head_random N_M` | Select up to `M` rows without replacement from the first `N` result records and emit them in their original order. |

Both output sampling modes can also read a JSONL file directly via
`--input`. See [usage](usage.md) for CLI setup and
[examples](examples.md) for complete pipelines.
