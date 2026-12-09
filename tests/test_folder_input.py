import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

CLI = Path(__file__).resolve().parents[1] / "src" / "main.py"


class FolderInputTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "rows"
        self.folder.mkdir()
        (self.folder / "b.JSONL").write_text('[1]\n{"score":3}\n')
        (self.folder / "a.jsonl").write_text('{"score":1}\n\nmalformed\n{"score":2}\n')
        (self.folder / "notes.txt").write_text("ignored\n")
        (self.folder / "archive").mkdir()
        (self.folder / "archive" / "old.jsonl").write_text('{"score":99}\n')
        (self.root / "pipeline.yaml").write_text("input: rows\nsteps: []\n")

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args], cwd=self.root, capture_output=True, text=True,
        )

    def test_reads_folder_in_filename_order_and_reports_invalid_rows(self) -> None:
        for args in (("pipeline.yaml",), ("-i", "rows")):
            with self.subTest(args=args):
                result = self.cli(*args, "-o", "result.jsonl")
                self.assertEqual(result.returncode, 0, result.stderr)
                lines = (self.root / "result.jsonl").read_text().splitlines()
                self.assertEqual([json.loads(line) for line in lines],
                                 [{"score": 1}, {"score": 2}, {"score": 3}])
                self.assertIn("rows/a.jsonl:3: invalid JSON", result.stderr)
                self.assertIn("rows/b.JSONL:1: expected a JSON object", result.stderr)

    def test_input_folder_overrides_yaml_file_and_sample_spans_files(self) -> None:
        (self.root / "pipeline.yaml").write_text("input: absent.jsonl\nsteps: []\n")
        result = self.cli("pipeline.yaml", "-i", "rows", "--sample", "head", "3", "-o", "result.jsonl")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "result.jsonl").read_text(), '{"score":1}\n{"score":2}\n{"score":3}\n')

    def test_check_reports_all_invalid_rows_and_validates_later_records(self) -> None:
        result = self.cli("pipeline.yaml", "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[3 records checked]", result.stdout)
        self.assertIn("rows/a.jsonl:3: invalid JSON", result.stderr)
        self.assertIn("rows/b.JSONL:1: expected a JSON object", result.stderr)

    def test_output_inside_input_folder_is_ignored_on_repeat_runs(self) -> None:
        for _ in range(2):
            result = self.cli("pipeline.yaml", "-o", "rows/result.jsonl")
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.folder / "result.jsonl").read_text(),
                         '{"score":1}\n{"score":2}\n{"score":3}\n')
