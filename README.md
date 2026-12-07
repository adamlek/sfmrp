# Simple Filter-Map-Reduce Pipelines

Run YAML-defined transformations, filters, and reductions on JSONL files.

As the name suggests, this is intended to be SIMPLE. However, the reality deviates from this ideal. In fact, the reality may in-fact drift "simple" towards "lazy" (good case), "cool" (good case), "cool but useless" (pretty good case), "derivative" (bad case), "complicated" (the worst possible case, this is the main battleground...). Anyway, enjoy!

## Quick start

From the repository root, use `uv` with Python 3.14 or later.

```sh
uv sync
uv run python src/main.py pipelines/orders.yaml
```

- [Usage](docs/usage.md) covers configuration, CLI flags, and the Python API.
- [Recipes](docs/recipes.md) shows how to combine individual operations.
- [Examples](docs/examples.md) walks through a complete pipeline and links to the bundled samples.
- [Future work](FUTURE_WORK.md) tracks proposed operations.
