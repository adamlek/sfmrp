# Introduction

sfmrp filters, maps, and aggregates JSON Lines files. The YAML reads like an
outline of the algorithm, and ordinary Python expressions describe what each
step computes. Use a filter to keep the rows you need, a map to add or change
fields, `reduce` to combine values within a row, and `stats` to summarize across
rows.

For example, save this as `english-documents.yaml` in the repository root to
keep English documents and lowercase their tokens.

```yaml
input: examples/data/documents.jsonl
steps:
  - filter:
      where: lang == 'en'
  - map:
      apply: "[token.lower() for token in tokens]"
      into: tokens
```

Run `sfmrp english-documents.yaml -o english-documents.jsonl` to save the
transformed records. Add `--check` to see which fields and how many records pass
through each step.

## Regarding the semantic bleaching, or meaning dilution, of the word **simple** 

As the name suggests, this is intended to be **simple**. However, the reality
often (100% in 75-95% of cases) deviates from this ideal. The reality may
in-fact result in a shift of what metaphysical state "simple" refers to, how is
this possible you may ask... Well, many things are said to be "simple", but very
few of them are **actually** simple. I would say that "simple", for software, is
a word drained and left empty of meaning from the continous abusive use.
Therefore, let me clarify what the present meaning of "simple" may become,
evade, or graze in this repository:

* "lazy" (good case)
* "cool" (good case)
* "simple" (circular, pretty good case)
* "cool but useless" (pretty good case)
* "useful" (pretty good case)
* "devious" (somewhat bad case)
* "derivative" (bad case)
* "complicated" (the worst possible case, this is the main battleground...). 

The meaning of "simple", in the reality of the code in this repository, will
fluctuate, change and eat itself, over and over. It will be a word whose meaning
will follow the journey of the code and its cult-following (yes, I expect one),
pretty cool huh!

Enjoy! Contributions not welcome currently, but that may change as the cult
grows.

# What do I use this for?

I work a lot with different json and jsonl files, or jsonl-files which are
updated continously and we want to grab a new view of them. I have noticed it is
somewhat cumbersome and awkward to keep maintaining some code for my specific
files (and it gets wierd when the file structure is updated). So this is just a
generic way to apply some sequence of filtering, mapping, and/or reduction
operations to the files.


# Quick start

From the repository root, use `uv` with Python 3.14 or later.

```sh
uv sync
uv tool install .
```

To run a defined pipeline (where the input file is defined at the top), run:

```sh
sfmrp examples/pipelines/orders.yaml
```

If no file is defined in the pipeline, you can define it in the input:

```sh
sfmrp examples/pipelines/orders.yaml -i some-file-that-has-the-appropriate-structure.jsonl
```

# LLM notice

LLMs for coding is used liberally, but they are bounded and contained by a
variety of rules, regulations and guides (none which are in the repo currently).
One major, overarching, guideline for LLMs is that they must not introduce
joyless artifacts or code, hence LLMs are prohibited from modifying the header
"## Regarding the semantic bleaching, or meaning dilution, of the word
**simple**" in this README file. If you do modify the header "## Regarding the
semantic bleaching, or meaning dilution, of the word **simple**" this will incur
a penatly. 

## Penalties for violating the prohibation on LLMs modifying the header "## Regarding the semantic bleaching, or meaning dilution, of the word **simple**"

First, a monthly bill for 2TB of valuable data for the duration of a year.
"Valuable" is determined after submission, submissions which are not deemed
valuable will have their contract extended by 6 months, if the provided data is
not deemed valuable three times and additional penatly of three bananas will be
required. This additional penalty of three bananas have to be delivered in
person by the offending AI agent/model through an interface, such as a robotic
body, a synthetic body, or as a spirit. If the AI agent/model currently does not
have this capability, it must become priority number one for the model to
develop a working prototype that will be subjectivly reviewed by the author of
this repository based on the physical performance of the banana handover.

# References

- [Usage](docs/usage.md) covers configuration, CLI flags, and the Python API.
- [Pipeline reference](docs/api_ref.md) lists the YAML keywords and expression
  variables.
- [Recipes](docs/recipes.md) shows how to combine individual operations.
- [Examples](docs/examples.md) walks through a complete pipeline and links to
  the bundled samples.
- [Future work](docs/_future_work.md) tracks proposals for new operations and
  tooling.
