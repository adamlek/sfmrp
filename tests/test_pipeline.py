import unittest

from sfmrp.config import Step
from sfmrp.pipeline import run_pipeline


def append_value(accumulator: dict[str, list[int]], row: dict[str, int]) -> dict[str, list[int]]:
    accumulator["values"].append(row["value"])
    return accumulator


class ReduceTests(unittest.TestCase):
    def test_mutating_reducer_starts_from_the_seed_each_time(self) -> None:
        seed = {"values": [0]}
        step = Step("reduce", append_value, "append_value", target="result", initial=seed)

        first = list(run_pipeline([{"value": 1}], (step,)))
        second = list(run_pipeline([{"value": 2}], (step,)))

        self.assertEqual(first, [{"result": {"values": [0, 1]}}])
        self.assertEqual(second, [{"result": {"values": [0, 2]}}])
        self.assertEqual(seed, {"values": [0]})
