import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

CLI = Path(__file__).resolve().parents[1] / "src" / "main.py"


class ParallelCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.rows = self.root / "rows"
        self.rows.mkdir()
        (self.rows / "a.jsonl").write_text(
            '{"name":"first","value":2,"active":true}\n\nmalformed\n'
            '{"name":"hidden","active":false}\n{"name":"second","value":1,"active":true}\n'
        )
        (self.rows / "b.jsonl").write_bytes(
            b'[1]\r\n{"name":"third","value":2,"active":true}'
        )
        self.config = self.root / "pipeline.yaml"
        self.config.write_text("""\
functions:
  mean: statistics.mean
steps:
  - filter:
      where: active is True
  - map:
      apply: mean([value, value * 3])
      into: score
  - write: [name, score]
""")

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args],
            cwd=self.root, capture_output=True, text=True, timeout=15,
        )

    def test_parallel_runs_match_serial_output_and_parse_reports(self) -> None:
        command = ("pipeline.yaml", "-i", "rows")
        expected = self.cli(*command, "-o", "serial.jsonl")
        actual = self.cli(*command, "--jobs", "2", "--batch-size", "2", "-o", "parallel.jsonl")
        self.assertEqual(expected.returncode, 0, expected.stderr)
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual(actual.stdout, "")
        self.assertEqual((self.root / "parallel.jsonl").read_bytes(), (self.root / "serial.jsonl").read_bytes())
        self.assertEqual(actual.stderr, expected.stderr)
        self.assertIn("rows/a.jsonl:3: invalid JSON", actual.stderr)
        self.assertIn("rows/b.jsonl:1: expected a JSON object", actual.stderr)

    def test_parallel_rows_reach_stateful_steps_in_input_order(self) -> None:
        self.config.write_text("""\
input: rows
steps:
  - filter:
      where: active
  - map:
      apply: value * 2
      into: score
  - sort:
      by: score
      order: desc
      take: 2
  - stats:
      accum: []
      update: accum + [name]
      into: top
""")
        actual = self.cli("pipeline.yaml", "--jobs", "2", "--batch-size", "1", "-o", "result.jsonl")
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual((self.root / "result.jsonl").read_text(), '{"top":["first","third"]}\n')

    def test_worker_failure_reports_its_line_and_preserves_output_file(self) -> None:
        self.config.write_text("""\
input: rows
steps:
  - map:
      apply: 1 / value
      into: inverse
""")
        (self.rows / "a.jsonl").write_text('{"value":1}\n{"value":0}\n')
        output = self.root / "result.jsonl"
        output.write_text('{"old":true}\n')
        result = self.cli("pipeline.yaml", "--jobs", "2", "--batch-size", "2", "-o", str(output))
        self.assertEqual(result.returncode, 1)
        self.assertIn("rows/a.jsonl:2: ZeroDivisionError", result.stderr)
        self.assertEqual(output.read_text(), '{"old":true}\n')

    def test_sampling_with_jobs_stops_before_unrequested_input(self) -> None:
        result = self.cli("-i", "rows", "--jobs", "2", "--sample", "head", "1", "-o", "sample.jsonl")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "sample.jsonl").read_text(), '{"name":"first","value":2,"active":true}\n')
        self.assertEqual(result.stderr, "")

    def test_check_with_jobs_uses_the_same_validation_as_serial(self) -> None:
        command = ("pipeline.yaml", "-i", "rows", "--check")
        expected = self.cli(*command)
        actual = self.cli(*command, "--jobs", "2")
        self.assertEqual(actual.returncode, 1)
        self.assertEqual(actual.stdout, expected.stdout)
        self.assertEqual(actual.stderr, expected.stderr)

    def test_unpicklable_intermediate_reports_worker_transfer_failure(self) -> None:
        self.config.write_text("""\
input: rows
steps:
  - map:
      apply: (n for n in range(3))
      into: values
  - stats:
      accum: 0
      update: accum + sum(values)
      into: total
""")
        result = self.cli("pipeline.yaml", "--jobs", "2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not transfer data from parallel worker", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_direct_parallel_input_handles_a_line_larger_than_a_batch(self) -> None:
        line = '{"value":"' + "x" * (1024 * 1024) + '"}'
        (self.rows / "a.jsonl").write_text(line + "\nmalformed\n")
        observed = self.cli("-i", "rows", "--jobs", "2", "-o", "result.jsonl")
        self.assertEqual(observed.returncode, 0, observed.stderr)
        self.assertEqual(
            (self.root / "result.jsonl").read_text(), line + '\n{"name":"third","value":2,"active":true}\n',
        )
        self.assertIn("rows/a.jsonl:2: invalid JSON", observed.stderr)
        self.assertIn("rows/b.jsonl:1: expected a JSON object", observed.stderr)
