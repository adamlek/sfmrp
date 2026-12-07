# Simple Filter-Map-Reduce Pipelines

Define simple Filter-Map-Reduce pipelines on data files with yaml.

## Expression-based steps

`input` is a JSONL path relative to the YAML file. Steps run in the order listed.

```yaml
input: data/sample.jsonl
functions:
  size: builtins.len
steps:
  - set-var:
      count: "size(values)"
  - keep: "count > 0"
  - reduce:
      into: total
      initial: 0
      update: "acc + count"
```

- `set-var` adds or replaces one field. Later steps can read it.
- `keep` passes through rows where the expression is truthy.
- `reduce` starts with `initial`, exposes the accumulator as `acc`, and emits one record under `into`.

Use `keep: {when: "active is True"}` to require the boolean `true`. For a
literal assignment, put `set-var`, `to`, and an optional `when` in the same step.

```yaml
- set-var: label
  to: "untitled"
  when: bool(label) is False
```

In the nested assignment form, put `when` under the target field alongside
`expression` for a computed value or `value` for a literal. If an assignment's
condition is false, the row passes through as it is.

Expressions are Python strings. Use `row["field name"]` for keys that cannot be
written as Python identifiers or that collide with built-ins, function aliases,
or context names. The optional `functions` mapping imports callables by dotted
path. Run only configurations you trust.

Use `by` and `value` together for a grouped reduction.

```yaml
- reduce:
    into: totals_by_category
    by: category
    value: amount
    initial: 0
    update: acc + value
```

Each key starts with its own copy of `initial`. For each row, `update` receives
that key's accumulator as `acc` and the evaluated contribution as `value`.
Row fields are also available. The step emits one mapping under `into`, or an
empty mapping for empty input. Keys must be hashable and compatible with JSON
object serialization when writing JSONL.

The reusable `ops.sum_products` function sums pairwise products. It stops
when either input ends and can be registered in the `functions` mapping.

## Legacy pipeline format

Configurations using `datafile` and `pipeline` remain supported.

```yaml
datafile: data/sample.jsonl

pipeline:
  map: 
    in_vars: a
    func: # lambda expression or function
  filter:
    in_vars: description
    func: # lambda expression or function

pipeline:
  filter:
    in_vars: c
    func: # lambda expression or function
  reduce:
    in_vars: a, b, d
    out_var: abd_reduced # new variable that we save the reduction to
    func: # lambda expression or function
```

This will load the datafile `data/sample.jsonl`, then run the first pipeline:

```yaml
pipeline:
  map: 
    in_vars: a
    func: # lambda expression or function
  filter:
    in_vars: description
    func: # lambda expression or function
```

followed by the second pipeline:

```yaml
pipeline:
  filter:
    in_vars: c
    func: # lambda expression or function
  reduce:
    in_vars: a, b, d
    out_var: abd_reduced # new variable that we save the reduction to
    func: # lambda expression or function
```
