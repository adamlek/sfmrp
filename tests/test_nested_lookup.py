import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sfmrp.check import check_spec
from sfmrp.config import Spec, load_spec
from sfmrp.pipeline import Records, run


class NestedLookupTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name) / "pipeline.yaml"
        self.data = self.config.with_name("rows.jsonl")

    def load(self, steps: str, rows: Records) -> Spec:
        self.config.write_text("input: rows.jsonl\nsteps:\n" + steps)
        self.data.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return load_spec(self.config)

    def test_select_dotted_path_and_literal_dotted_field(self) -> None:
        spec = self.load("""\
  - map:
      select:
        cool_key: 0.1.2.3.cool_key
        literal: metrics.cpu
        nested: [metrics, cpu]
      apply:
        result: "[cool_key, literal, nested]"
  - write: result
""", [{
            "0": {"1": [None, None, [None, None, None, {"cool_key": None}]]},
            "metrics.cpu": 7,
            "metrics": {"cpu": 9},
        }])
        self.assertEqual(list(run(spec)), [{"result": [None, 7, 9]}])
        self.assertTrue(check_spec(spec).ok)

    def test_bare_field_lookup_works_for_native_and_compiled_expressions(self) -> None:
        spec = self.load("""\
  - map:
      apply:
        doubled: cool_key * factor
        values: "[cool_key for _ in range(2)]"
  - write: [doubled, values]
""", [
            {"details": [{"cool_key": 3}], "factor": 2},
            {"cool_key": 4, "nested": {"cool_key": 99, "factor": 3}},
            {"details": [{"coolKey": 5}], "factor": 2},
        ])
        self.assertEqual(list(run(spec)), [
            {"doubled": 6, "values": [3, 3]},
            {"doubled": 12, "values": [4, 4]},
            {"doubled": 10, "values": [5, 5]},
        ])
        self.assertTrue(check_spec(spec).ok)

    def test_fuzzy_search_uses_best_available_key_during_a_normal_cli_run(self) -> None:
        self.load("""\
  - map:
      select:
        cool_key: cool_key
      apply: cool_key
      into: result
  - write: result
""", [
            {"other": {"cool_keys": 1}, "details": [{"coolKey": 5}]},
            {"data": {"coolKey": 2, "cool_key": 7}},
        ])
        cli = Path(__file__).resolve().parents[1] / "src" / "main.py"
        output = self.config.with_name("result.jsonl")
        result = subprocess.run(
            [sys.executable, str(cli), str(self.config), "-o", str(output)],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout, "")
        self.assertEqual(output.read_text(), '{"result":5}\n{"result":7}\n')

    def test_check_reports_ambiguity_and_run_chooses_a_deterministic_path(self) -> None:
        spec = self.load("""\
  - map:
      select: [cool_key]
      apply: cool_key
      into: result
  - write: result
""", [
            {"b": {"cool_key": 2}, "a": {"cool_key": 1}},
            {"deep": {"nested": {"cool_key": 3}}, "shallow": {"cool_key": 4}},
        ])
        report = check_spec(spec)
        self.assertFalse(report.ok)
        self.assertIn("a.cool_key", report.reports[0].error)
        self.assertIn("b.cool_key", report.reports[0].error)
        self.assertEqual(list(run(spec)), [{"result": 1}, {"result": 4}])

    def test_check_reports_fuzzy_ties_and_runs_use_the_same_ranking(self) -> None:
        spec = self.load("""\
  - map:
      select:
        found: cool_key
      apply: found
      into: result
  - write: result
""", [{"second": {"cool-key": 2}, "first": {"coolKey": 1}}])
        report = check_spec(spec)
        self.assertFalse(report.ok)
        self.assertIn("first.coolKey", report.reports[0].error)
        self.assertIn("second.cool-key", report.reports[0].error)
        self.assertEqual(list(run(spec)), [{"result": 1}])

    def test_selected_scope_does_not_make_unbound_nested_names_available(self) -> None:
        spec = self.load("""\
  - map:
      select: [details]
      apply: cool_key
      into: result
""", [{"details": {"cool_key": 1}}])
        with self.assertRaisesRegex(NameError, "cool_key"):
            list(run(spec))

    def test_missing_dotted_path_reports_the_requested_path(self) -> None:
        spec = self.load("""\
  - map:
      select: {found: details.1.cool_key}
      apply: found
      into: result
""", [{"details": [None]}])
        report = check_spec(spec)
        self.assertFalse(report.ok)
        self.assertIn("details.1.cool_key", report.reports[0].error)

    def test_unmatched_field_fails_in_check_and_normal_runs(self) -> None:
        spec = self.load("""\
  - map:
      apply: cool_key
      into: result
""", [{"details": {"voltage": 5}}])
        report = check_spec(spec)
        self.assertFalse(report.ok)
        self.assertIn("name 'cool_key' is not defined", report.reports[0].error)
        with self.assertRaisesRegex(NameError, "cool_key"):
            list(run(spec))

    def test_filter_reduce_and_write_use_nested_fields(self) -> None:
        spec = self.load("""\
  - filter:
      where: active
  - stats:
      select: {group: details.group, value: details.value}
      by: group
      accum: {}
      update: "dict(total=accum.get('total', 0) + value)"
      into: groups
  - write: groups.main.total
""", [
            {"details": {"active": True, "group": "main", "value": 2}},
            {"active": False},
            {"details": {"active": True, "group": "main", "value": 3}},
        ])
        self.assertEqual(list(run(spec)), [{"groups.main.total": 5}])
        self.assertTrue(check_spec(spec).ok)
