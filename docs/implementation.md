# Implementation notes

## Configuration and expressions

The YAML loader retains mappings as ordered key-value pairs so configuration
validation can detect duplicate keys. For a literal reduction seed, the
parser converts nested mappings back to ordinary Python dictionaries.
Each reduction and each group get a fresh copy of the seed.

Expressions compile once when the configuration loads. Simple expressions
that refer directly to row fields can use Python's `operator` functions.
Other expressions evaluate in a scope that supplies the row, built-ins, and
configured functions. The scope also resolves field names inside
comprehensions and generators. The separate `sfmrp.ops.compile_lambda` function
checks the full lambda syntax before replacing a simple lambda with an
equivalent operator. Run expressions and functions only from configurations
you trust.

The runner binds a step's selected fields once per row. All expressions
in a multi-field map read those same inputs, and the runner merges the
results into the row. A reduction can evaluate an initial expression for
each new accumulator and a finish expression once the update loop ends.

## Execution and validation

The runner and checker share the same step implementations. The checker
collects counts and field types as rows pass through each step, then tries to
encode the output with the same encoder as a normal run. Output encoding
converts dictionary keys such as integer group keys to strings. File output
replaces the destination only after writing succeeds.

The CLI reads the `--check` flag before parsing `--sample` because
validation takes one sample argument and output sampling takes two.

## Random sampling

For small samples, the reservoir uses Li's Algorithm L to draw the gap
between replacements. For dense samples, it draws a replacement decision
for each row. The sparse sampler still consumes rows it skips so that input
and pipeline errors surface. The formula uses `expm1` when the replacement
probability is close to one to preserve precision.
[Reservoir-sampling algorithms](https://doi.org/10.1145/198429.198435)
