import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sfmrp.check import check_spec
from sfmrp.config import load_spec
from sfmrp.pipeline import run


class OutputTests(unittest.TestCase):
    def test_cli_requires_explicit_output_without_a_write_step(self) -> None:
        cli = Path(__file__).resolve().parents[1] / "src" / "main.py"
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents.jsonl").write_text(
                '{"lang":"sv","tokens":["Hej"]}\n{"lang":"en","tokens":["Hello","WORLD"]}\n'
            )
            config = root / "pipeline.yaml"
            config.write_text("""\
input: documents.jsonl
output: configured.jsonl
steps:
  - filter:
      where: lang == 'en'
  - map:
      apply: "[token.lower() for token in tokens]"
      into: tokens
""")
            command = [sys.executable, str(cli), str(config)]
            expected = b'{"lang":"en","tokens":["hello","world"]}\n'

            result = subprocess.run(command, cwd=root, capture_output=True, check=True)
            self.assertEqual(result.stdout, b"")
            self.assertEqual(result.stderr, b"")

            redirected = subprocess.run(
                [*command, "-o", "explicit.jsonl"], cwd=root, capture_output=True, check=True,
            )
            self.assertEqual(redirected.stdout, b"")
            self.assertEqual((root / "explicit.jsonl").read_bytes(), expected)
            self.assertFalse((root / "configured.jsonl").exists())

    def test_cli_input_supplies_or_overrides_the_pipeline_input(self) -> None:
        cli = Path(__file__).resolve().parents[1] / "src" / "main.py"
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings = root / "settings"
            settings.mkdir()
            config = settings / "pipeline.yaml"
            (settings / "default.jsonl").write_text('{"label":"configured"}\n')
            (root / "override.jsonl").write_text('{"label":"override","other":10}\n')

            for flag, yaml_input in (("-i", "input: default.jsonl\n"), ("--input", "")):
                with self.subTest(flag=flag):
                    config.write_text(yaml_input + "write: [label]\n")
                    command = [sys.executable, str(cli), str(config), flag, "override.jsonl"]
                    result = subprocess.run(
                        [*command, "-o", "result.jsonl"], cwd=root, capture_output=True, check=True,
                    )
                    self.assertEqual(result.stdout, b"")
                    self.assertEqual((root / "result.jsonl").read_bytes(), b'{"label":"override"}\n')

                    checked = subprocess.run(
                        [*command, "--check"], cwd=root, capture_output=True, check=True,
                    )
                    self.assertIn(b"Data: override.jsonl  [1 records checked]", checked.stdout)

    def test_cli_writes_selected_fields_to_configured_path_or_override(self) -> None:
        cli = Path(__file__).resolve().parents[1] / "src" / "main.py"
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings = root / "settings"
            settings.mkdir()
            (settings / "rows.jsonl").write_text('{"label":"first","other":10}\n')
            config = settings / "pipeline.yaml"
            config.write_text("""\
input: rows.jsonl
output: generated/selected.jsonl
write: [label]
""")
            command = [sys.executable, str(cli), str(config)]
            configured = settings / "generated" / "selected.jsonl"
            override = root / "override.jsonl"

            subprocess.run([*command, "--check"], cwd=root, capture_output=True, check=True)
            self.assertFalse(configured.parent.exists())

            subprocess.run([*command, "-o", "override.jsonl"], cwd=root, capture_output=True, check=True)
            self.assertEqual(override.read_bytes(), b'{"label":"first"}\n')
            self.assertFalse(configured.exists())

            result = subprocess.run(command, cwd=root, capture_output=True, check=True)
            self.assertEqual(result.stdout, b"")
            self.assertEqual(configured.read_bytes(), override.read_bytes())

    def test_write_runs_final_steps_and_computes_output_fields(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            config.with_name("rows.jsonl").write_text(
                '{"active":true,"values":[1,2]}\n'
                '{"active":false}\n'
                '{"active":true,"values":[3,-1]}\n'
            )
            config.write_text("""\
input: rows.jsonl
steps:
  - write:
      steps:
        - filter:
            where: active is True
        - map:
            apply: "[value for value in values if value > 0]"
            into: positives
        - stats:
            into: selected
            accum: []
            update: accum + positives
      fields:
        total: sum(selected)
        doubled: "[value * 2 for value in selected]"
""")
            spec = load_spec(config)
            output = list(run(spec))
            check = check_spec(spec)

        self.assertEqual(output, [{"total": 6, "doubled": [2, 4, 6]}])
        self.assertTrue(check.ok, check.reports)

    def test_full_check_catches_a_failure_after_the_schema_sample(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            config.with_name("rows.jsonl").write_text('{"value":1}\n' * 100 + '{"unexpected":2}\n')
            config.write_text("""\
input: rows.jsonl
steps:
  - map:
      apply: value * 2
      into: doubled
  - write: doubled
""")
            spec = load_spec(config)
            sampled = check_spec(spec, 100)
            full = check_spec(spec)

        self.assertTrue(sampled.ok)
        self.assertFalse(full.ok)
        self.assertEqual(full.sample_size, 101)
        self.assertIn("input record 101", full.reports[0].error)
        self.assertIn("NameError", full.reports[0].error)

    def test_check_validates_json_input_and_output_serialization(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            records = config.with_name("rows.jsonl")
            config.write_text("""\
input: rows.jsonl
steps:
  - write:
      fields:
        distinct: set(values)
""")
            spec = load_spec(config)

            records.write_text('{"values":[1]}\n')
            self.assertIn("output record 1: TypeError", check_spec(spec).error)

            records.write_text("\n[1]\n")
            self.assertIn("rows.jsonl:2: expected a JSON object", check_spec(spec).error)

            records.write_text("{bad}\n")
            self.assertIn("rows.jsonl:1: invalid JSON", check_spec(spec).error)

    def test_check_does_not_run_operations_on_rows_filtered_out(self) -> None:
        with TemporaryDirectory() as temporary:
            config = Path(temporary) / "pipeline.yaml"
            config.with_name("rows.jsonl").write_text('{"active":false}\n')
            config.write_text("""\
input: rows.jsonl
steps:
  - filter:
      where: active is True
  - write: missing
""")
            check = check_spec(load_spec(config))

        self.assertTrue(check.ok)
        self.assertEqual(check.reports[-1].records_out, 0)
