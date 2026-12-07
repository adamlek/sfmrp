# Recipes

These recipes use the [readings.jsonl example](examples.md#write-your-first-pipeline).
For a snippet that starts with a list item, start a configuration with
`input: readings.jsonl` and paste the snippet under `steps`. Try each recipe
separately. See the [usage guide](usage.md) for CLI commands and expression syntax.

| YAML key | Use it to |
| --- | --- |
| `set-var` | Add or replace a field, assign a literal, or set a field only when a condition holds. |
| `keep` | Filter rows by a boolean, a comparison, membership, or a combination of conditions. |
| `reduce` | Count rows, find a maximum, or calculate a separate total for each key. |
| `write` | Choose fields to emit, compute output values, or run final steps before selecting fields. |
| `functions` | Give an importable Python function a short name to use in expressions. |

## Add, replace, or default a field

`set-var` assigns one field per step. Later steps can read the field, and a
step that assigns an existing field replaces its value. Put a literal under
`to` and an optional condition under `when`. When the condition is false, the
row passes through as it is.

```yaml
- set-var:
    label: 'row["display name"]'
- set-var: label
  to: "unnamed"
  when: "label == ''"
- set-var:
    high_reading:
      expression: reading * 10
      when: reading >= 10
- set-var:
    needs_review:
      value: true
      when: reading < 10
```

The first two steps give blank labels a default. The third computes
`high_reading` only for readings of at least 10. The last assigns a literal
boolean only for readings below 10.

## Filter rows or add a flag

`keep` passes rows through when its condition is truthy. Use `is True` when
the field must contain the JSON boolean `true`. Use `set-var` to record the
result of a condition on each row.

```yaml
- keep:
    when: active is True
- set-var:
    above_threshold: reading >= 10
```

A filter also accepts the shorthand `keep: "reading >= 10"`. To skip rows
where a field is missing or null, guard the comparison first.

```yaml
- keep:
    when: 'row.get("reading") is not None and reading >= 10'
```

Combine membership and range checks to keep readings from selected devices.
This keeps readings 12 and 18 from device `a` in the example input.

```yaml
- keep:
    when: "device in {'a', 'c'} and 10 <= reading < 20"
```

## Reduce all rows to one result

`reduce` starts with a fresh copy of `initial`. For each row, `update`
receives the current accumulator as `acc`. Its return value becomes the
next accumulator. The step emits one record under the field named by
`into`. Empty input emits the seed. Any later step sees the result record.

Count the rows that reach the reduction.

```yaml
- reduce:
    into: row_count
    initial: 0
    update: acc + 1
```

Find the highest reading. YAML `null` becomes Python `None` in the update.

```yaml
- reduce:
    into: highest_reading
    initial: null
    update: reading if acc is None else max(acc, reading)
- set-var:
    reached_threshold: highest_reading is not None and highest_reading >= 15
```

The final assignment reads the reduction's result. The example input
produces `{"highest_reading":18,"reached_threshold":true}`.

## Reduce by key

Supply both `by` and `value` to aggregate separately for each key. The
pipeline evaluates both expressions on each row, gives each new key its
own copy of `initial`, and updates each group in input order. Inside
`update`, `acc` is the current group's accumulator and `value` is the
evaluated contribution. The original row fields are still available.

Save this example as `totals.yaml` next to `readings.jsonl`.

```yaml
input: readings.jsonl
steps:
  - keep:
      when: active is True
  - reduce:
      into: totals_by_device
      by: device
      value: reading
      initial: 0
      update: acc + value
```

```sh
uv run python src/main.py totals.yaml
```

```json
{"totals_by_device":{"a":30,"b":8}}
```

To count readings per device, give every row a contribution of one. Use the
quoted expression `"1"` so YAML passes it as an expression string.

```yaml
- reduce:
    into: counts_by_device
    by: device
    value: "1"
    initial: 0
    update: acc + value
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
  sum_products: ops.sum_products
steps:
  - set-var:
      sample_mean: average(samples)
  - set-var:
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
  - keep:
      when: active is True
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
      - keep:
          when: active is True
      - set-var:
          adjusted: reading * 2
      - reduce:
          into: total
          initial: 0
          update: acc + adjusted
    fields: [total]
```
