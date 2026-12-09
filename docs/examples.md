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
| [Orders](../pipelines/orders.yaml) | Keep shipped orders, calculate their totals, and sum qualifying revenue by customer. |
| [Documents](../pipelines/documents.yaml) | Keep English documents, lowercase their tokens, and write a sorted vocabulary to `data/vocabulary.jsonl`. |
| [Sensors](../pipelines/sensors.yaml) | Find the warmest active sensor with readings. |
| [Nested](../pipelines/nested.yaml) | Keep ready reports with measurements, average their temperatures, and write selected fields using path and automatic key lookup. |

In a reduction, the `accum` key sets the starting value. The `accum`
variable then holds the result built up so far. For orders, it starts at
zero for each customer. For documents, it starts as an empty set of
tokens. For sensors, it starts as `null` until a sensor qualifies.

Run the orders sample.

```sh
sfmrp pipelines/orders.yaml
```

The orders pipeline filters for shipped orders, calculates their totals,
and sums totals above 15 by customer.

```json
{"revenue_by_customer":{"alice":34.99,"bob":120.0,"carol":65.97}}
```

Use the [recipes](recipes.md) to try other operations with the same input.
