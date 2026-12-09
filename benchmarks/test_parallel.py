import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .strategies import STRATEGIES, run_parallel, run_serial, run_serial_lines
from .workloads import WORKLOADS, write_input, write_pipeline


class ParallelBenchmarkTests(unittest.TestCase):
    def test_strategies_emit_the_same_filtered_rows_in_input_order(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "cheap.yaml"
            write_input(root / "rows.jsonl", 9)
            write_pipeline(config, WORKLOADS["cheap"])
            expected = sha256(b"".join(
                f'{{"id":{number},"score":{2 * number}}}\n'.encode()
                for number in (1, 2, 3, 4, 6, 7, 8, 9)
            )).hexdigest()

            self.assertEqual(run_serial(config), expected)
            self.assertEqual(run_serial_lines(config, batch_size=4), expected)
            for strategy in STRATEGIES:
                with self.subTest(strategy=strategy):
                    self.assertEqual(run_parallel(config, strategy, workers=2, batch_size=4), expected)
