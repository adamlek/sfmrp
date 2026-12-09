import errno
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

CLI = Path(__file__).resolve().parents[1] / "src" / "main.py"


class CliProgressTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "rows.jsonl").write_text('{"value":1}\n{"value":2}\n')
        (self.root / "pipeline.yaml").write_text(
            "input: rows.jsonl\nsteps:\n  - filter:\n      where: value > 0\n"
        )

    def test_normal_run_without_a_destination_has_no_captured_output(self) -> None:
        result = self.cli("pipeline.yaml", stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a pseudo-terminal")
    def test_terminal_progress_with_serial_and_parallel_execution(self) -> None:
        for jobs in ("1", "2"):
            with self.subTest(jobs=jobs):
                result, terminal = self.terminal_cli("pipeline.yaml", "--jobs", jobs)
                self.assertEqual(result.returncode, 0, terminal)
                self.assertEqual(result.stdout, "")
                self.assertIn("0% input", terminal)
                self.assertIn("100% input", terminal)
                self.assertTrue(terminal.endswith("\r\x1b[2K"))
                self.assertNotIn("\n", terminal)

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a pseudo-terminal")
    def test_final_stats_prints_after_the_progress_bar_clears(self) -> None:
        (self.root / "pipeline.yaml").write_text(
            "input: rows.jsonl\nsteps:\n  - stats: {apply: sum(value), into: total}\n"
        )
        for jobs in ("1", "2"):
            with self.subTest(jobs=jobs):
                result, terminal = self.terminal_cli("pipeline.yaml", "--jobs", jobs, shared_terminal=True)
                self.assertEqual(result.returncode, 0, terminal)
                self.assertIn("100% input", terminal)
                self.assertTrue(terminal.endswith('\r\x1b[2K{"total":3}\r\n'), terminal)

    def test_stats_only_prints_when_final_and_without_a_destination(self) -> None:
        config = self.root / "pipeline.yaml"
        stats = "input: rows.jsonl\nsteps:\n  - stats: {apply: sum(value), into: total}\n"
        config.write_text(stats)
        result = self.cli("pipeline.yaml", "-o", "result.jsonl", stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual((self.root / "result.jsonl").read_text(), '{"total":3}\n')

        config.write_text(stats + "  - map: {apply: total * 2, into: doubled}\n")
        result = self.cli("pipeline.yaml", stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a pseudo-terminal")
    def test_sample_leaves_the_terminal_clear(self) -> None:
        result, terminal = self.terminal_cli("-i", "rows.jsonl", "--sample", "head", "1", "-o", "sample.jsonl")
        self.assertEqual(result.returncode, 0, terminal)
        self.assertEqual(result.stdout, "")
        self.assertEqual((self.root / "sample.jsonl").read_text(), '{"value":1}\n')
        self.assertTrue(terminal.endswith("\r\x1b[2K"))
        self.assertNotIn("\n", terminal)

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a pseudo-terminal")
    def test_run_leaves_only_errors_and_can_still_write_results(self) -> None:
        rows = self.root / "rows.jsonl"
        rows.write_text('{"value":1}\ninvalid\n{"value":2}\n')
        result, terminal = self.terminal_cli("-i", "rows.jsonl")
        self.assertEqual(result.returncode, 0, terminal)
        self.assertEqual(result.stdout, "")
        printed = re.sub(r"[^\r\n]*\r\x1b\[2K", "", terminal)
        self.assertEqual(len(printed.splitlines()), 1)
        self.assertIn("rows.jsonl:2: invalid JSON", printed)

        output = self.root / "result.jsonl"
        result, written_terminal = self.terminal_cli(
            "pipeline.yaml", "-q", "--jobs", "2", "-o", str(output),
        )
        self.assertEqual(result.returncode, 0, written_terminal)
        self.assertEqual(result.stdout, "")
        self.assertEqual(written_terminal, printed)
        self.assertEqual(output.read_text(), '{"value":1}\n{"value":2}\n')

    @unittest.skipUnless(hasattr(os, "openpty"), "requires a pseudo-terminal")
    def test_check_keeps_the_validation_report(self) -> None:
        result, terminal = self.terminal_cli("pipeline.yaml", "--check")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Steps\n  1. filter", result.stdout)
        self.assertEqual(terminal, "")

    def cli(self, *args: str, stderr: int, stdout: int = subprocess.PIPE) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CLI), *args], cwd=self.root, timeout=15, text=True,
            stdout=stdout, stderr=stderr, env={**os.environ, "TERM": "xterm-256color"},
        )

    def terminal_cli(self, *args: str, shared_terminal: bool = False) -> tuple[subprocess.CompletedProcess[str], str]:
        master, slave = os.openpty()
        try:
            try:
                result = self.cli(*args, stderr=slave, stdout=slave if shared_terminal else subprocess.PIPE)
            finally:
                os.close(slave)
            chunks = []
            while True:
                try:
                    chunk = os.read(master, 4096)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                chunks.append(chunk)
            return result, b"".join(chunks).decode("utf-8")
        finally:
            os.close(master)
