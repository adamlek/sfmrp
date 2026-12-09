import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sfmrp.sampling import head_random

CLI = Path(__file__).resolve().parents[1] / "src" / "main.py"


class SamplingTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "rows.jsonl"
        self.output = self.root / "sample.jsonl"
        self.source.write_text("\n".join(json.dumps({"value": n}) for n in range(12)))
        (self.root / "pipeline.yaml").write_text("""\
input: rows.jsonl
steps:
  - filter:
      where: value % 2 == 1
  - write:
      fields:
        scaled: value * 10
""")

    def cli(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=self.root, capture_output=True, text=True, check=check,
        )

    def test_head_stops_before_a_malformed_row(self) -> None:
        self.source.write_text(' \t\r\n{"value":0}\n{"value":1}\nmalformed\n')
        for input_args in (("rows.jsonl",), ("--input", "rows.jsonl")):
            with self.subTest(input_args=input_args):
                result = self.cli("--sample", "head", "2", *input_args, "-o", "sample.jsonl")
                self.assertEqual(self.output.read_text(), '{"value":0}\n{"value":1}\n')
                self.assertEqual(result.stderr, "")

    def test_head_random_stops_before_a_malformed_row(self) -> None:
        self.source.write_text('{"value":0}\n{"value":1}\nmalformed\n')
        result = self.cli("rows.jsonl", "--sample", "head_random", "2_1", "-o", "sample.jsonl")
        self.assertIn(self.output.read_text(), ('{"value":0}\n', '{"value":1}\n'))
        self.assertEqual(result.stderr, "")

    def test_head_random_reports_malformed_rows_and_keeps_sampling(self) -> None:
        self.source.write_text('{"value":0}\n' * 100 + "malformed\n")
        result = self.cli("rows.jsonl", "--sample", "head_random", "101_1", "-o", "sample.jsonl")
        self.assertEqual(self.output.read_text(), '{"value":0}\n')
        self.assertIn("rows.jsonl:101: invalid JSON", result.stderr)

    def test_head_random_streams_when_the_whole_prefix_is_selected(self) -> None:
        rows = iter(range(3))
        sample = head_random(rows, 5, 5)

        self.assertEqual(next(sample), 0)
        self.assertEqual(next(rows), 1)

    def test_sparse_sample_uses_the_available_prefix_at_end_of_input(self) -> None:
        sample = list(head_random(iter(range(37)), 10_000, 5))

        self.assertEqual(len(sample), 5)
        self.assertEqual(sample, sorted(set(sample)))
        self.assertTrue(set(sample) <= set(range(37)))

    def test_zero_sample_reads_no_rows(self) -> None:
        self.source.write_text("malformed\n")
        for mode, count in (("head", "0"), ("head_random", "10_0")):
            with self.subTest(mode=mode):
                result = self.cli("rows.jsonl", "--sample", mode, count, "-o", "sample.jsonl")
                self.assertEqual(self.output.read_text(), "")
                self.assertEqual(result.stderr, "")

    def test_head_samples_after_the_final_pipeline_step(self) -> None:
        self.cli("pipeline.yaml", "--sample", "head", "2", "-o", "sample.jsonl")
        self.assertEqual(self.output.read_text(), '{"scaled":10}\n{"scaled":30}\n')

    def test_head_random_selects_unique_rows_from_the_prefix_in_order(self) -> None:
        for source, field, prefix in (
            ("rows.jsonl", "value", {0, 1, 2, 3}),
            ("pipeline.yaml", "scaled", {10, 30, 50, 70}),
        ):
            with self.subTest(source=source):
                self.cli(source, "--sample", "head_random", "4_2", "-o", "sample.jsonl")
                values = [json.loads(line)[field] for line in self.output.read_text().splitlines()]
                self.assertEqual(len(values), 2)
                self.assertTrue(set(values) <= prefix)
                self.assertLess(values[0], values[1])

    def test_head_random_keeps_all_available_rows_when_the_sample_is_larger(self) -> None:
        self.cli("pipeline.yaml", "--sample", "head_random", "8_7", "-o", "sample.jsonl")
        values = [json.loads(line)["scaled"] for line in self.output.read_text().splitlines()]
        self.assertEqual(values, [10, 30, 50, 70, 90, 110])

    def test_invalid_sample_sizes_are_usage_errors(self) -> None:
        for mode, count in (("head", "-1"), ("head", "1_2"), ("head_random", "5"), ("head_random", "5_-2")):
            with self.subTest(mode=mode, count=count):
                result = self.cli("rows.jsonl", "--sample", mode, count, check=False)
                self.assertEqual(result.returncode, 2)
                self.assertIn("--sample", result.stderr)

    def test_legacy_check_sample_still_limits_the_input(self) -> None:
        result = self.cli("--check", "--sample", "2", "pipeline.yaml")
        self.assertIn("[2 records sampled]", result.stdout)
        self.assertIn("[2 -> 1 record]", result.stdout)
