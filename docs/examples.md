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
      select: [active]
      where: active is True
  - map:
      select: [reading]
      apply: reading * 2
      into: doubled_reading
```

```sh
sfmrp active-readings.yaml
```

```jsonl
{"device":"a","active":true,"reading":12,"display name":"","samples":[10,14],"doubled_reading":24}
{"device":"a","active":true,"reading":18,"display name":"North","samples":[17,19],"doubled_reading":36}
{"device":"b","active":true,"reading":8,"display name":"","samples":[7,9],"doubled_reading":16}
```

## Sample pipelines

Each sample uses the `input` and `steps` schema and ships with matching
JSONL input.

| Pipeline | What it demonstrates |
| --- | --- |
| [Orders](../pipelines/orders.yaml) | A per-order total, a filter for qualifying shipments, and revenue grouped by customer. |
| [Documents](../pipelines/documents.yaml) | Keep English documents, lowercase their tokens, and write a sorted vocabulary to `data/vocabulary.jsonl`. |
| [Sensors](../pipelines/sensors.yaml) | Keep active sensors, find the peak reading for each, and return the sensor with the highest peak. |

In a reduction, `accum` is the accumulator, the result built up so far.
For orders, each customer's accumulator starts at zero and grows with
each qualifying order. For documents, it holds the unique tokens seen
so far. For sensors, it holds the warmest sensor seen so far.

Run the orders sample.

```sh
sfmrp pipelines/orders.yaml
```

The orders pipeline calculates order totals, keeps qualifying shipped orders,
and sums their revenue by customer.

```json
{"revenue_by_customer":{"alice":34.99,"bob":120.0,"carol":65.97}}
```

Use the [recipes](recipes.md) to try other operations with the same input.
