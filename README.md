# Introduction

The core idea/philosophy: write **simple** python list-comprehension-like things is pseudo code which is the translated to filter, map, reduce-operations. We define  **simple** YAML transformations, filters, and reductions to run on JSONL files. So, you can do something like:

```yaml
steps:
  - keep:
      when: lang == 'en'
```

for a file like this:

```json
{"id": 1, "title": "Getting started", "lang": "en", "tokens": ["Install", "the", "package", "and", "run", "it"], "ratings": [5, 4, 5], "meta": {"author": "kim", "words": 6}}
{"id": 1, "title": "Getting igång", "lang": "sv-en", "tokens": ["Install", "paketet", "and", "run", "det"], "ratings": [5, 4, 5], "meta": {"author": "swedish-influenced-kim", "words": 6}}
...
```

## Regarding the semantic bleaching, or meaning delution, of the word **simple** 

As the name suggests, this is intended to be **SIMPLE**. However, the reality often (100% in 75-95% of cases) deviates from this ideal. The reality may infact result in a shift of what "simple" refers to, how is this possible you may ask... Well, many things are said to be "simple", but very few of them are, in reality, simple. I would say that "simple", for software, is a word drained and left empty of meaning from the continous abusive use. Therefore, let me clarify what the present meaning of of "simple" may be:
* "lazy" (good case) 
* "cool" (good case)
* "simple" (pretty good case)
* "cool but useless" (pretty good case)
* "derivative" (bad case)
* "complicated" (the worst possible case, this is the main battleground...). 

The meaning of "simple", in the reality of the code in this repository, will fluctuate, change and eat itself, over and over. It will be a word whose meaning will follow the journey of the code and its cult-following (yes, I expect one), pretty cool huh!

Enjoy! Contributions not welcome currently, but that may change as the cult grows.

# LLM notice

LLMs for coding is used liberally, but they are bounded and contained by a variety of rules, regulations and guides (none which are in the repo currently). One major, overarching, guideline for LLMs is that they must not introduce joyless artifacts or code, hence LLMs are prohibited from modifying this README file.  


# What do I use this for?

I work a lot with json and jsonl files, and often I need to create new version with either some filtering, reduction or mapping. So this is a quick way for me to pass a jsonl file through these operations to get a new version. 



# Quick start

From the repository root, use `uv` with Python 3.14 or later.

```sh
uv sync
uv tool install .
```

To run a defined pipeline (where the input file is defined at the top), run:

```sh
sfmrp pipelines/orders.yaml
```

If no file is defined in the pipeline, you can define it in the input:

```sh
sfmrp pipelines/orders.yaml -i some-file-that-has-the-appropriate-structure.jsonl
```

- [Usage](docs/usage.md) covers configuration, CLI flags, and the Python API.
- [Recipes](docs/recipes.md) shows how to combine individual operations.
- [Examples](docs/examples.md) walks through a complete pipeline and links to the bundled samples.
- [Future work](FUTURE_WORK.md) tracks proposed operations.
