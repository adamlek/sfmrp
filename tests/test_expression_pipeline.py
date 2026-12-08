import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sfmrp.check import check_spec
from sfmrp.config import load_spec
from sfmrp.pipeline import run


class ExpressionPipelineTests(unittest.TestCase):
    def test_legacy_configuration_is_rejected(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            config.write_text("""\
datafile: records.jsonl
pipeline:
  filter:
    in_vars: active
    apply: true
    func: "lambda active: active"
""")
            with self.assertRaisesRegex(ValueError, "unknown configuration keys"):
                load_spec(config)

    def test_grouped_reduction_has_an_independent_seed_for_each_key(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            records = config.with_name("records.jsonl")
            records.write_text(
                '{"category":"a","left":[2,3],"right":[10,20,999],"value":42}\n'
                '{"category":"b","left":[2],"right":[6],"value":42}\n'
                '{"category":"A","left":[],"right":[100],"value":42}\n'
            )
            config.write_text("""\
input: records.jsonl
functions:
  products: ops.sum_products
steps:
  - set-var:
      score: products(left, right)
  - reduce:
      into: scores
      by: category.upper()
      value: score * 2
      initial: {observations: [0]}
      update: "acc['observations'].append(value) or acc"
""")
            spec = load_spec(config)
            first = list(run(spec))
            check = check_spec(spec, 10)
            second = list(run(spec))
            records.write_text("")
            empty = list(run(spec))

        expected = [{"scores": {"A": {"observations": [0, 160, 0]}, "B": {"observations": [0, 24]}}}]
        self.assertEqual(first, expected)
        self.assertEqual(second, expected)
        self.assertEqual(empty, [{"scores": {}}])
        self.assertTrue(check.ok, check.reports)

    def test_conditional_assignment_and_keep(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            config.with_name("records.jsonl").write_text(
                '{"active":true,"label":"","size":3}\n'
                '{"active":true,"label":"custom"}\n'
                '{"active":false,"label":""}\n'
                '{"active":1,"label":"truthy but not true"}\n'
            )
            config.write_text("""\
input: records.jsonl
steps:
  - keep:
      when: active is True
  - set-var:
      score:
        expression: size * 2
        when: not label
  - set-var: label
    to: default
    when: bool(label) is False
""")
            spec = load_spec(config)
            result = list(run(spec))
            check = check_spec(spec, 10)

        self.assertEqual(result, [
            {"active": True, "label": "default", "size": 3, "score": 6},
            {"active": True, "label": "custom"},
        ])
        self.assertTrue(check.ok, check.reports)

    def test_expressions_use_row_fields_aliases_and_accumulator(self) -> None:
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "records.jsonl").write_text(
                '{"enabled":true,"values":[1,2],"factor":3,"acc":"a","len":99}\n'
                '{"enabled":false}\n'
                '{"enabled":true,"values":[1],"factor":8,"acc":"b","len":99}\n'
            )
            config = directory / "pipeline.yaml"
            config.write_text("""\
input: records.jsonl
functions:
  add: operator.add
steps:
  - keep: "enabled and values"
  - set-var:
      score: "add(sum(value * factor for value in values), len(values))"
  - set-var:
      threshold: "score + factor"
  - keep: "threshold > 10"
  - reduce:
      into: scores
      initial: {}
      update: "acc.update({row['acc']: score}) or acc"
""")
            spec = load_spec(config)
            results = [list(run(spec)), list(run(spec))]
            check = check_spec(spec, 100)

        self.assertEqual(results, [[{"scores": {"a": 11, "b": 9}}]] * 2)
        self.assertTrue(check.ok, check.reports)

    def test_empty_input_keeps_the_reduction_seed(self) -> None:
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "empty.jsonl").touch()
            config = directory / "pipeline.yaml"
            config.write_text("""\
input: empty.jsonl
steps:
  - set-var:
      derived: "source + 1"
  - reduce:
      into: result
      initial: 0
      update: "acc + derived"
""")
            spec = load_spec(config)
            result = list(run(spec))
            check = check_spec(spec, 10)

        self.assertEqual(result, [{"result": 0}])
        self.assertTrue(check.ok, check.reports)
