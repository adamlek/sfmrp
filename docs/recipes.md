# Recipes

These recipes use the [readings.jsonl example](examples.md#write-your-first-pipeline).
For a snippet that starts with a list item, start a configuration with
`input: readings.jsonl` and paste the snippet under `steps`. Try each recipe
separately. See the [usage guide](usage.md) for CLI commands and expression syntax.

| YAML key | Use it to |
| --- | --- |
| `map` | Compute and add or replace one or more fields on each row. |
| `filter` | Keep rows that satisfy a predicate. |
| `sort` | Order rows by a key or emit the top or bottom N rows. |
| `reduce` | Combine field values or array elements within each row. |
| `stats` | Count rows, find a maximum, or calculate a separate total for each key across the stream. |
| `write` | Choose fields to emit, compute output values, or run final steps before selecting fields. |
| `functions` | Give an importable Python function a short name to use in expressions. |

## Add, replace, or default a field

Use `apply` and `into` to assign a single field. This example binds the
input field `display name` to `name` and gives blank labels a default.

```yaml
- map:
    select: {name: "display name"}
    apply: "name or 'unnamed'"
    into: label
```

Use a mapping under `apply` to compute multiple fields. Every expression
reads the same input row. Put a calculation in a subsequent step when it
needs a field produced by this one.

```yaml
- map:
    select: [reading, samples]
    apply:
      high_reading: reading * 10
      needs_review: reading < 10
      sample_count: len(samples)
```

## Filter rows or add a flag

`filter` passes rows through when its `where` expression is truthy. Use
`is True` when the field must contain the JSON boolean `true`. Use `map`
to record the result of a condition on each row.

```yaml
- filter:
    where: active is True
- map:
    apply: reading >= 10
    into: above_threshold
```

To skip rows where a field is missing or null, omit `select` and guard the
comparison first.

```yaml
- filter:
    where: 'row.get("reading") is not None and reading >= 10'
```

Combine membership and range checks to keep readings from selected devices.
This keeps readings 12 and 18 from device `a` in the example input.

```yaml
- filter:
    select: [device, reading]
    where: "device in {'a', 'c'} and 10 <= reading < 20"
```

## Sort or take the top rows

Use `sort.by` to choose a sort key. This example returns the two highest
readings in descending order. Equal readings keep their input order.

```yaml
- sort:
    by: reading
    order: desc
    take: 2
```

Omit `take` to sort the whole stream. When you need only a few results
from a large input, `take` limits the number of rows the sort keeps in memory.

## Reduce values within each row

Sum the elements of `samples` and add the total to the current row.

```yaml
- reduce:
    select: [samples]
    apply: sum
    into: sample_total
```

## Aggregate one field across rows

Use a field name directly in the expression. This example calculates
the mean and sample standard deviation of `reading`
across the rows that reach `stats`. The keys under `apply` name the
result fields.

```yaml
input: readings.jsonl
functions:
  mean: statistics.mean
  std: statistics.stdev
steps:
  - stats:
      apply:
        mean_reading: mean(reading)
        std_reading: std(reading)
        count: len(reading)
```

Each expression sees the values from the rows reaching `stats`.
Sample standard deviation needs at least two readings.

## Aggregate with an accumulator

`accum` sets the starting value for the reduction. For each row, `update`
receives the result so far as `accum` and returns its new value.
The step emits one record under the field named by `into`.
When no rows reach the step, it emits the initial accumulator, with
`finish` applied if supplied. Later steps receive the result record.

Count the rows that reach the reduction.

```yaml
- stats:
    into: row_count
    accum: 0
    update: accum + 1
```

Find the highest reading. YAML `null` becomes Python `None` in the update.

```yaml
- stats:
    into: highest_reading
    accum: null
    update: reading if accum is None else max(accum, reading)
- map:
    apply: highest_reading is not None and highest_reading >= 15
    into: reached_threshold
```

The final assignment reads the reduction's result. The example input
produces `{"highest_reading":18,"reached_threshold":true}`.

Use `finish` to compute the result once after the last update. It receives
the final `accum`, with built-ins and configured functions available.

```yaml
- stats:
    select: [device]
    accum: "set()"
    update: accum.union([device])
    finish: sorted(accum)
    into: devices
```

YAML lists, mappings, numbers, booleans, and null can be used as initial
values. A string under `accum` is a Python expression evaluated without
row fields. To seed a literal string, write `accum: "'start'"`.

## Aggregate by key

Use `by` to aggregate separately for each key. The pipeline evaluates the
key for each row and gives each new key a fresh accumulator. Inside
`update`, `accum` is the current group's accumulator and the selected row
fields are available. If supplied, `finish` runs once for each group's
final accumulator.

Save this example as `totals.yaml` next to `readings.jsonl`.

```yaml
input: readings.jsonl
steps:
  - filter:
      where: active is True
  - stats:
      select: [device, reading]
      into: totals_by_device
      by: device
      accum: 0
      update: accum + reading
```

```sh
sfmrp totals.yaml -o totals.jsonl
```

```json
{"totals_by_device":{"a":30,"b":8}}
```

Count readings per device by adding one for each row.

```yaml
- stats:
    into: counts_by_device
    by: device
    accum: 0
    update: accum + 1
```

An empty input produces an empty mapping under `into`. Use hashable keys
that can be serialized as JSON object keys. Strings are the simplest
choice. The engine streams the input while keeping the accumulator for
each distinct key in memory.

## Import and reuse functions

The optional top-level `functions` mapping gives an importable Python
callable a name you can use in expressions. The following configuration
uses a standard-library function and the library's pairwise product sum.

```yaml
input: readings.jsonl
functions:
  average: statistics.mean
  sum_products: sfmrp.ops.sum_products
steps:
  - map:
      select: [samples]
      apply:
        sample_mean: average(samples)
        weighted_sample_sum: "sum_products(samples, [1, 2])"
```

`sum_products` multiplies matching pairs and adds the products. It stops
when either input ends. For the first row, `sample_mean` is `12` and
`weighted_sample_sum` is `38`.

## Choose where and what to write

The optional top-level `output` path resolves relative to the YAML file.
`-o` overrides it and resolves relative to the current working directory.
Use a final `write` step to emit just the listed fields.

```yaml
input: readings.jsonl
output: out/selected-readings.jsonl
steps:
  - filter:
      where: active is True
  - write: [device, reading]
```

For one field, use `write: reading`. You can also use `write` as a
top-level shortcut for the final step.

Use a `fields` mapping to name or compute each output field. Expressions
read the same input row, so one output expression cannot refer to
another output field defined alongside it.

```yaml
- write:
    fields:
      device_id: device
      samples_above_ten: "[sample for sample in samples if sample > 10]"
      doubled_samples: "[sample * 2 for sample in samples]"
      sample_total: sum(samples)
```

For a final filter, transformation, or reduction across rows, put those
operations under `write.steps`. The selection under `fields` runs after
the nested steps.

```yaml
- write:
    steps:
      - filter:
          where: active is True
      - map:
          apply: reading * 2
          into: adjusted
      - stats:
          into: total
          accum: 0
          update: accum + adjusted
    fields: [total]
```
