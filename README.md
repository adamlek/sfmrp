# Introduction
Run YAML-defined transformations, filters, and reductions on JSONL files.

As the name suggests, this is intended to be SIMPLE. However, the reality deviates from this ideal. The reality may infact result in a shift of what "simple" refers to, how is this possible you may ask... Well, many things are said to be "simple", but very few of them are, in reality, simple. I would say that "simple", for software, is a word drained and left empty of meaning from the continous abusive use. Therefore, let me clarify what the present meaning of of "simple" may be:
* "lazy" (good case) 
* "cool" (good case)
* "simple" (pretty good case)
* "cool but useless" (pretty good case)
* "derivative" (bad case)
* "complicated" (the worst possible case, this is the main battleground...). 

The meaning of "simple", in the reality of the code in this repository, will fluctuate, change and eat itself, over and over. It will be a word whose meaning will follow the journey of the code and its cult-following (yes, I expect one), pretty cool huh!

Enjoy! Contributions not welcome currently, but may change.

# What do I use this for?
I work a lot with json and jsonl files, and often I need to create new version with either some filtering, reduction or mapping. So this is a quick way for me to pass a jsonl file through these operations to get a new version. 


# Quick start

From the repository root, use `uv` with Python 3.14 or later.

```sh
uv sync
uv run python src/main.py pipelines/orders.yaml
```

- [Usage](docs/usage.md) covers configuration, CLI flags, and the Python API.
- [Recipes](docs/recipes.md) shows how to combine individual operations.
- [Examples](docs/examples.md) walks through a complete pipeline and links to the bundled samples.
- [Future work](FUTURE_WORK.md) tracks proposed operations.
