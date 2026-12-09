# Examples

Run the commands from the repository root after setting up the environment. [Usage guide](usage.md)

## Write your first pipeline

Save the following input as `readings.jsonl`.

```jsonl
{"device":"a","active":true,"reading":12,"display name":"","samples":[10,14]}
{"device":"b","active":false,"reading":7,"display name":"West","samples":[6,8]}
{"device":"a","active":true,"reading":18,"display name":"North","samples":[17,19]}
{"device":"b","active":true,"reading":8,"display name":"","samples":[7,9]}
```

Save this configuration as `active-readings.yaml` next to it. `input` resolves
relative to the YAML file, and `steps` run in the listed order.

```yaml
input: readings.jsonl
steps:
  - filter:
      where: active is True
  - map:
      apply: reading * 2
      into: doubled_reading
```

```sh
sfmrp active-readings.yaml -o active-readings.jsonl
```

```jsonl
{"device":"a","active":true,"reading":12,"display name":"","samples":[10,14],"doubled_reading":24}
{"device":"a","active":true,"reading":18,"display name":"North","samples":[17,19],"doubled_reading":36}
{"device":"b","active":true,"reading":8,"display name":"","samples":[7,9],"doubled_reading":16}
```

## Sample pipelines

Bundled pipelines live in `examples/pipelines/` with their inputs in
`examples/data/`. Example files written to disk go under `examples/out/`.

| Pipeline | What it demonstrates |
| --- | --- |
| [Orders](../examples/pipelines/orders.yaml) | Keep shipped orders, calculate their totals, and sum qualifying revenue by customer. |
| [Documents](../examples/pipelines/documents.yaml) | Keep English documents, lowercase their tokens, and write a sorted vocabulary to `examples/out/vocabulary.jsonl`. |
| [Sensors](../examples/pipelines/sensors.yaml) | Compute each active sensor row's mean, then calculate the mean and sample standard deviation of those means. |
| [Nested](../examples/pipelines/nested.yaml) | Keep ready reports with measurements, average their temperatures, and write selected fields using path and automatic key lookup. |
| [Sort readings](../examples/pipelines/sort-readings.yaml) | Read two files from a folder and sort all six readings by temperature. |
| [Top readings](../examples/pipelines/top-readings.yaml) | Read the same folder and return the three warmest readings. |

In a `stats` step, the `accum` key sets the starting value. The `accum`
variable then holds the result built up so far. For orders, it starts at
zero for each customer. For documents, it starts as an empty set of
tokens. The sensors pipeline uses `reduce` to average each row's readings
and `stats` to summarize the resulting `mean_temperature` values. To use
the bundled small input, run
`sfmrp examples/pipelines/sensors.yaml -i examples/data/sensors.jsonl -o examples/out/sensor-mean.jsonl`.

Run the orders sample.

```sh
sfmrp examples/pipelines/orders.yaml -o examples/out/orders.jsonl
```

The orders pipeline filters for shipped orders, calculates their totals,
and sums totals above 15 by customer.

```json
{"revenue_by_customer":{"alice":34.99,"bob":120.0,"carol":65.97}}
```

## Sort readings from multiple files

```sh
sfmrp examples/pipelines/sort-readings.yaml -o examples/out/sorted-readings.jsonl
sfmrp examples/pipelines/top-readings.yaml -o examples/out/top-readings.jsonl
```

The top-three run emits `north-02`, `south-01`, then `south-02`. The two
readings at 25.0 retain their input order, with the north file read first.

Use the alternate input folder to see recovery from a malformed JSON line
and a JSON array where a record is expected.

```sh
sfmrp examples/pipelines/top-readings.yaml -i examples/data/ranked-readings/with-errors -o examples/out/top-readings.jsonl
sfmrp examples/pipelines/top-readings.yaml -i examples/data/ranked-readings/with-errors --check
```

The normal run reports both line errors and saves the top three valid
readings. The check reports both errors, validates four records, and exits
with status 1.

Use the [recipes](recipes.md) to try other operations with the same input.
