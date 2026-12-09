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
  - stats:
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

    def test_reduce_and_stats_compute_per_row_and_overall_means(self) -> None:
        self.config.write_text("""\
input: rows.jsonl
functions:
  mean: statistics.mean
steps:
  - filter:
      where: active is True
  - reduce:
      select: [readings]
      apply: mean
      into: mean_temperature
  - stats:
      apply: mean(mean_temperature)
      into: overall_mean_temperature
""")
        self.data.write_text(
            '{"active":true,"readings":[2,4,6]}\n'
            '{"active":false,"readings":[100]}\n'
            '{"active":true,"readings":[10]}\n'
        )
        spec = load_spec(self.config)
        self.assertEqual(list(run(spec)), [{"overall_mean_temperature": 7}])
        report = check_spec(spec)
        self.assertTrue(report.ok, report.reports)
        self.assertIn("reduce select=[readings]", report.reports[-2].summary)
        self.assertEqual(report.reports[-2].records_out, 2)
        self.assertIn("stats select=[mean_temperature]", report.reports[-1].summary)
        self.assertIn("apply=`mean(mean_temperature)`", report.reports[-1].summary)

    def test_reduce_combines_selected_fields_and_preserves_the_row(self) -> None:
        rows = [{"scores": {"left": 2, "right": 3}, "id": "a"}]
        spec = self.load("""\
  - reduce:
      select: {left: scores.left, right: scores.right}
      apply: sum
      into: score
""", rows)
        self.assertEqual(list(run(spec)), [{**rows[0], "score": 5}])
        self.assertTrue(check_spec(spec).ok)

    def test_field_stats_checks_every_selected_value(self) -> None:
        spec = self.load("""\
  - stats:
      select: {active: details.active}
      apply: any
      into: any_active
""", [{"details": {"active": True}}, {"details": {"active": False}}])
        self.assertEqual(list(run(spec)), [{"any_active": True}])
        report = check_spec(spec)
        self.assertTrue(report.ok, report.reports)
        self.assertEqual(report.reports[0].records_in, 2)

    def test_stats_applies_multiple_functions_to_the_same_field(self) -> None:
        self.config.write_text("""\
input: rows.jsonl
functions:
  mean: statistics.mean
  std: statistics.stdev
steps:
  - filter:
      where: value > 0
  - stats:
      select: [value]
      apply:
        has_values: any
        first: next
        average: mean
        sample_std: std
        len: len(value)
        count: len
        spread: max(value) - min(value)
""")
        self.data.write_text('{"value":2}\n{"value":-100}\n{"value":4}\n{"value":6}\n')
        spec = load_spec(self.config)
        self.assertEqual(list(run(spec)), [{
            "has_values": True, "first": 2, "average": 4, "sample_std": 2,
            "len": 3, "count": 3, "spread": 4,
        }])
        report = check_spec(spec)
        self.assertTrue(report.ok, report.reports)
        self.assertEqual(report.reports[-1].records_in, 3)
        self.assertIn("'sample_std' = `std`", report.reports[-1].summary)

    def test_stats_counts_the_selected_field_with_either_apply_form(self) -> None:
        for operation in ("len", "len(values)"):
            with self.subTest(operation=operation):
                spec = self.load(f"""\
  - stats:
      select: {{values: nested.value}}
      apply: {operation}
      into: count
""", [{"nested": {"value": 2}}, {"nested": {"value": 4}}])
                self.assertEqual(list(run(spec)), [{"count": 2}])
                self.data.write_text("")
                self.assertEqual(list(run(spec)), [{"count": 0}])

    def test_stats_expressions_infer_fields_and_respect_local_names(self) -> None:
        spec = self.load("""\
  - stats:
      apply:
        count: len(reading)
        total_weight: sum(weight)
        weighted_total: sum([value * factor for value, factor in zip(reading, weight)])
""", [
            {"reading": 5, "details": {"weight": 3}},
            {"reading": 2, "details": {"weight": 4}},
        ])
        self.assertEqual(list(run(spec)), [{"count": 2, "total_weight": 7, "weighted_total": 23}])
        self.assertTrue(check_spec(spec).ok)

    def test_named_stats_rejects_empty_outputs_and_into(self) -> None:
        for options, message in (
            ("apply: {}", "at least one"),
            ("apply: {total: sum}, into: total", "into"),
            ("apply: {total: unknown_function}", "unknown_function"),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, message):
                self.load(f"  - stats: {{select: [value], {options}}}\n")

    def test_field_stats_requires_one_field_and_a_named_function(self) -> None:
        for options, message in (
            ("select: [a, b], apply: sum", "exactly one"),
            ("select: [a], apply: unknown_function", "function"),
            ("select: [a], apply: sum, by: b", "by"),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, message):
                self.load(f"  - stats: {{{options}, into: total}}\n")

    def test_sort_and_take_preserve_input_order_for_equal_keys(self) -> None:
        rows = [
            {"id": "a", "metrics": {"score": 4}},
            {"id": "b", "metrics": {"score": 1}},
            {"id": "c", "metrics": {"score": 4}},
            {"id": "d", "metrics": {"score": 9}},
        ]
        for settings, expected in (
            ("", ["b", "a", "c", "d"]),
            ("      order: desc\n      take: 2\n", ["d", "a"]),
            ("      take: 2\n", ["b", "a"]),
            ("      take: 9\n", ["b", "a", "c", "d"]),
            ("      take: 0\n", []),
        ):
            with self.subTest(settings=settings):
                spec = self.load("""\
  - sort:
      select: {score: metrics.score}
      by: score
""" + settings + "  - write: id\n", rows)
                self.assertEqual(list(run(spec)), [{"id": name} for name in expected])
                self.assertTrue(check_spec(spec).ok)

    def test_sort_rejects_bad_order_or_take(self) -> None:
        for setting, message in (
            ("order: sideways", "sort.*order"),
            ("take: -1", "sort.*take"),
            ("take: true", "sort.*take"),
            ("take: 1.5", "sort.*take"),
        ):
            with self.subTest(setting=setting), self.assertRaisesRegex(ValueError, message):
                self.load(f"  - sort:\n      by: score\n      {setting}\n")

    def test_grouped_reduce_finishes_each_group_and_starts_with_a_fresh_seed(self) -> None:
        spec = self.load("""\
  - stats:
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
  - stats:
      accum: "'start'"
      update: accum
      into: result
""")
        self.assertEqual(list(run(spec)), [{"result": "start"}])

    def test_removed_operation_keywords_are_rejected(self) -> None:
        for step, keyword in (
            ("  - keep: active\n", "keep"),
            ("  - set-var: {amount: '1'}\n", "set-var"),
            ("  - reduce: {accum: 0, update: accum, into: result}\n", "stats"),
            ("  - stats: {by: name, value: score, accum: 0, update: accum, into: result}\n", "value"),
            ("  - stats: {initial: 0, update: accum, into: result}\n", "initial"),
        ):
            with self.subTest(keyword=keyword), self.assertRaisesRegex(ValueError, keyword):
                self.load(step)

    def test_acc_is_unbound_in_reductions_without_a_matching_field(self) -> None:
        for update, finish in (("acc + value", "accum"), ("accum + value", "acc * 2")):
            with self.subTest(update=update, finish=finish):
                spec = self.load(f"""\
  - stats:
      accum: 0
      update: {update}
      finish: {finish}
      into: result
""", [{"value": 3}])
                with self.assertRaisesRegex(NameError, "'acc'"):
                    list(run(spec))

    def test_accum_refers_to_the_reduction_state_when_a_row_has_that_field(self) -> None:
        spec = self.load("""\
  - stats:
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
