# Future work

These are proposals. The YAML snippets are sketches of possible syntax.
For the keywords sfmrp accepts today, see the [pipeline reference](api_ref.md).

## Make pipelines easier to check

### Require a condition

A `require` step could make an assumption visible next to the calculation
that relies on it. In the orders pipeline, require one price for each
quantity before computing the total.

```yaml
- require:
    select: [quantities, prices]
    where: len(quantities) == len(prices)
    message: Each quantity needs a matching price.
```

Passing rows would continue downstream. A failure would name the step,
input row, and message. A later extension could collect several failures
in a single `--check` run.

### Run fixture cases against a pipeline

Let authors give a pipeline a few input rows and expected output rows.
A fixture for the sensor pipeline could cover two equal temperature peaks
and make the tie-breaking rule explicit. Tests could also cover empty
streams and missing fields without relying on the bundled datasets.

### Inspect one row as it moves through a pipeline

Extend the execution plan to show which stages pass through, drop,
expand, or aggregate rows and which stages buffer state. A trace for one
row could show its selected inputs and computed values at each step.
For a reduction, show what that row contributes and how it changes
`accum`. This would make it easier to track down a field change or an
unexpected filter result.

## Reshape streams

### Expand a collection into rows

An `expand` step could turn each order into one row per item while carrying
its other fields forward. The step would preserve item order and emit
zero rows for an empty collection.

```yaml
- expand:
    select: [items]
    apply: items
    into: item
```

### Project fields before a later step

An intermediate `project` step could keep a known set of fields, rename
them, or compute a new record before passing it on. This would help when
normalizing two different input schemas or dropping large fields before
an aggregation. Each output expression could use the same input row,
following the rule used by multi-field `map` and `write`.

### Enrich rows from a small lookup table

An order stream could look up a category or supplier in a separate
product file. Keep the lookup in memory and stream the orders through it.
The design needs clear rules for duplicate lookup keys and unmatched
rows. Starting with one lookup value per key would keep the output row
count easy to predict.

### Offer structured predicates for common cases

Explore a YAML form of `filter.where` with `all`, `any`, and `not` for
membership, ranges, and field checks. Define evaluation order and
short-circuiting. Give missing fields and JSON null distinct tests so a
predicate can say which one it intends to match.

## Choose representative rows

### Keep the first row for each key

A `distinct` step could evaluate a key expression and keep the first row
for each key in input order. For example, keep the first event for each
`(device, session)` pair. Memory would grow with the number of unique
keys. A variant for already grouped input could release a completed key.

### Sample inside a pipeline

The CLI already samples a file or the final output of a pipeline. A
`sample` step could sample between operations. For example, filter for
failed events, sample those events, then calculate summaries over the sample.

```yaml
- sample:
    method: reservoir
    size: 100
    seed: 42
```

| Method | Use and cost |
| --- | --- |
| First N rows | Pass through the first `size` rows and stop requesting input. |
| Random fraction | Make one independent keep decision per row with probability `fraction`. |
| Fixed-size random sample | Scan the eligible stream once, retain up to `size` rows, and emit the selected rows in source order. |
| Stable fraction by key | Make a repeatable keep decision from the key, so all rows with the same key stay together when the input is reordered. |

For a fixed-sized sample, use the whole eligible stream when it contains
fewer rows than requested. Document how many input rows an
early-terminating sample reads under `--check`. Stable sampling could
also support reproducible evaluation splits by customer or device.

## Summarize larger or ordered streams

### Compute several named measures in one pass

An `aggregate` step could compute count, sum, min, max, and mean together.
These are common enough to justify named operations with documented
rules for empty input and null values. For example, a per-device mean
needs only a running sum and count per key.

```yaml
- aggregate:
    by: device
    into: summary_by_device
    measures:
      count:
        using: count
      mean_reading:
        using: mean
        value: reading
```

### Emit running totals and rolling windows

A running reduction could add the updated accumulator to each row.
That would let an order report show cumulative revenue by customer
or a sensor stream show a maximum over the last ten readings. Define
whether a window follows arrival order or a timestamp, and how to handle
rows that arrive out of order.

### Keep the top or bottom records per group

`sort` with `take` can rank records across the stream. A grouped variant
could keep the best or worst `N` records per key, such as the top three
sales for each product. A heap can bound memory by `N` per group.

### Emit one record per group and spill large aggregations

Offer one result record per group so grouped reductions can feed directly
into later filters and maps. For very large group counts, explore spilling
accumulators to disk. Parallel merging would require the operation to
declare how partial accumulators combine and what order matters.
