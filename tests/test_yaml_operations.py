import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sfmrp.check import check_spec
from sfmrp.config import Spec, format_plan, load_spec
from sfmrp.pipeline import Records, run


class YamlOperationTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name) / "pipeline.yaml"
        self.data = self.config.with_name("rows.jsonl")

    def load(self, steps: str, rows: Records = ()) -> Spec:
        self.config.write_text("input: rows.jsonl\nsteps:\n" + steps)
        self.data.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return load_spec(self.config)

    def test_map_outputs_use_the_same_selected_inputs(self) -> None:
        spec = self.load("""\
  - filter:
      select: [lang]
      where: lang == 'en'
  - map:
      select:
        words: tokens
        prefix: label
      apply:
        label: "'changed'"
        tokens: "[prefix + word.lower() for word in words]"
  - map:
      apply: len(tokens)
      into: count
""", [
            {"lang": "sv"},
            {"lang": "en", "label": "!", "tokens": ["HI"], "other": 1},
        ])
        self.assertEqual(list(run(spec)), [
            {"lang": "en", "label": "changed", "tokens": ["!hi"], "other": 1, "count": 1},
        ])
        report = check_spec(spec)
        self.assertTrue(report.ok, report.reports)
        self.assertIn("words", report.reports[1].summary)

    def test_reduce_finishes_the_accumulator_including_on_empty_input(self) -> None:
        spec = self.load("""\
  - reduce:
      select: [tokens]
      accum: "set()"
      update: "accum.union(tokens)"
      finish: "[token.upper() for token in sorted(accum)]"
      into: vocabulary
""", [{"tokens": ["b", "a"]}, {"tokens": ["a", "c"]}])
        self.assertEqual(list(run(spec)), [{"vocabulary": ["A", "B", "C"]}])
        self.assertEqual(list(run(spec)), [{"vocabulary": ["A", "B", "C"]}])
        self.assertTrue(check_spec(spec).ok)
        plan = "\n".join(format_plan(spec))
        self.assertIn("accum=`set()`", plan)
        self.assertIn("finish=", plan)
        self.data.write_text("")
        self.assertEqual(list(run(spec)), [{"vocabulary": []}])

    def test_grouped_reduce_finishes_each_group_and_starts_with_a_fresh_seed(self) -> None:
        spec = self.load("""\
  - reduce:
      select:
        group: category
        value: score
      by: group
      accum: "list()"
      update: "accum.append(value) or accum"
      finish: "sum(accum) / len(accum)"
      into: averages
""", [
            {"category": "a", "score": 1},
            {"category": "b", "score": 10},
            {"category": "a", "score": 3},
        ])
        self.assertEqual(list(run(spec)), [{"averages": {"a": 2.0, "b": 10.0}}])
        self.assertTrue(check_spec(spec).ok)
        self.data.write_text("")
        self.assertEqual(list(run(spec)), [{"averages": {}}])

    def test_reduction_evaluates_string_seed_without_optional_keys(self) -> None:
        spec = self.load("""\
  - reduce:
      accum: "'start'"
      update: accum
      into: result
""")
        self.assertEqual(list(run(spec)), [{"result": "start"}])

    def test_removed_operation_keywords_are_rejected(self) -> None:
        for step, keyword in (
            ("  - keep: active\n", "keep"),
            ("  - set-var: {amount: '1'}\n", "set-var"),
            ("  - reduce: {by: name, value: score, accum: 0, update: accum, into: result}\n", "value"),
            ("  - reduce: {initial: 0, update: accum, into: result}\n", "initial"),
        ):
            with self.subTest(keyword=keyword), self.assertRaisesRegex(ValueError, keyword):
                self.load(step)

    def test_acc_is_unbound_in_reductions_without_a_matching_field(self) -> None:
        for update, finish in (("acc + value", "accum"), ("accum + value", "acc * 2")):
            with self.subTest(update=update, finish=finish):
                spec = self.load(f"""\
  - reduce:
      accum: 0
      update: {update}
      finish: {finish}
      into: result
""", [{"value": 3}])
                with self.assertRaisesRegex(NameError, "'acc'"):
                    list(run(spec))

    def test_accum_refers_to_the_reduction_state_when_a_row_has_that_field(self) -> None:
        spec = self.load("""\
  - reduce:
      accum: 0
      update: accum + value
      into: result
""", [{"value": 3, "accum": 100}, {"value": 2, "accum": 200}])
        self.assertEqual(list(run(spec)), [{"result": 5}])

    def test_selection_restricts_the_named_fields_in_an_expression(self) -> None:
        spec = self.load("""\
  - map:
      select: [left]
      apply: left + right
      into: result
""", [{"left": 1, "right": 2}])
        report = check_spec(spec)
        self.assertFalse(report.ok)
        self.assertIn("right", report.reports[0].error)

    def test_map_rejects_mixed_output_forms_and_duplicate_select_names(self) -> None:
        for step, message in (
            ("  - map: {apply: {value: '1'}, into: value}\n", "map.*into"),
            ("  - filter: {select: [lang, lang], where: lang}\n", "duplicate.*lang"),
        ):
            with self.subTest(step=step), self.assertRaisesRegex(ValueError, message):
                self.load(step)
