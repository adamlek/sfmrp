import unittest

from config import Step
from pipeline import run_pipeline


def append_value(accumulator: dict[str, list[int]], value: int) -> dict[str, list[int]]:
    accumulator["values"].append(value)
    return accumulator


class ReduceTests(unittest.TestCase):
    def test_mutating_reducer_starts_from_the_seed_each_time(self) -> None:
        seed = {"values": [0]}
        step = Step("reduce", ("value",), append_value, "append_value", out_var="result", initial=seed)

        first = list(run_pipeline([{"value": 1}], (step,)))
        second = list(run_pipeline([{"value": 2}], (step,)))

        self.assertEqual(first, [{"result": {"values": [0, 1]}}])
        self.assertEqual(second, [{"result": {"values": [0, 2]}}])
        self.assertEqual(seed, {"values": [0]})
