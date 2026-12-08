# Future work

These are proposals for generic operations. The YAML illustrates possible
syntax. For operations available today, see the [recipes](docs/recipes.md).

## Filter

### Compose predicates in YAML

Allow `keep.when` to combine structured predicates with `all`, `any`, and
`not`. This would make common conditions such as membership, ranges, and
field presence readable in YAML.

```yaml
- keep:
    when:
      all:
        - field: enabled
          equals: true
        - field: score
          greater_than_or_equal: 10
```

Define evaluation order and short-circuiting. Provide separate checks for a
missing field and a field whose value is null.

### Keep the first row for each key

Add a `distinct` step that evaluates a key expression and emits the first
row for each key, in input order. This would support deduplication by one
field or a composite key. Memory would grow with the number of unique keys.
A last-occurrence variant would need to buffer rows or require input grouped
by key.

### Sample rows

The CLI can already sample a JSONL file or the final output of a pipeline.
See [Sample records](docs/usage.md#sample-records) for the available modes.

Add a `sample` step that selects from the rows reaching that step. A filter
before sampling defines the eligible population, and later steps consume
the selected rows. The existing `--check --sample N` limits validation to a
prefix of the input file.

```yaml
- sample:
    method: reservoir
    size: 100
    seed: 42
```

| Method | Implementation |
| --- | --- |
| First N rows | Pass through the first `size` rows in order. This needs constant extra memory and can stop reading upstream after that many rows. |
| Random fraction | Use a step-local random generator to make an independent keep decision with probability `fraction` for each row. This streams in input order and produces a variable number of rows. A seed reproduces the selection for the same input order. |
| Fixed-size random sample | Use reservoir sampling without replacement. Fill a buffer with the first `size` rows. At row `i`, draw uniformly from 1 through `i` and replace that buffer slot only if the draw is at most `size`. Read the full stream and store at most `size` rows. Keep original positions so the selected rows can be emitted in input order. |
| Stable fraction by key | Hash a canonical representation of a key expression with a stable hash and compare the result with a threshold. The same key is kept or dropped together, even if the input is reordered. |

Use the full population when it is smaller than the requested fixed size.
Validate that `size` is a non-negative integer and `fraction` is between
zero and one. A later `by` option could support stratified sampling with a
separate reservoir per key. Document how many input rows an
early-terminating sample reads during `--check`.

## Map

### Select and rename fields

Add an operation that selects and renames fields before later pipeline
steps. A mapping from output names to expressions would support the same
selection syntax as the final `write` operation.

```yaml
- select-vars:
    identifier: row["record id"]
    score: round(raw_score, 2)
```

Evaluate every expression against the input row so assignments in the same
step are independent.

### Expand a collection into rows

Add an `expand` step that emits one row per item in an iterable, copies
the other fields, and stores the item in a named output field. Preserve
item order and emit zero rows for an empty iterable. This would let later
steps filter or aggregate items individually.

```yaml
- expand:
    from: entries
    into: entry
```

## Reduce

### Calculate several aggregates in one pass

Add named reducers for common operations such as count, sum, minimum,
maximum, and mean. A single aggregation could calculate several measures
for the whole stream or per key.

```yaml
- aggregate:
    into: summary_by_key
    by: record_key
    measures:
      count:
        using: count
      mean_score:
        using: mean
        value: score
```

Specify how each reducer handles empty input and null values. A mean can
keep a running sum and count, so it only needs constant state per group.

### Emit running and windowed results

Add a running reduction that writes the updated accumulator to each row,
with optional grouping. Extend it with fixed-size windows for operations
such as a rolling maximum over the last ten rows. Define window boundaries
and input ordering explicitly, especially for timestamp-based windows.

### Keep the top or bottom records

Add a bounded reduction that selects the top or bottom `n` records using a
sort expression. Retain at most `n` records per group and break ties in
input order so results are stable.

### Scale grouped reductions beyond memory

Allow grouped reducers to emit one row per key and optionally spill
accumulators to disk. Parallel reduction could be available when an
operation declares an identity, an associative merge, and any ordering
requirements. Include those contracts in the configuration so users can
choose whether the parallel operation preserves the result they need.
