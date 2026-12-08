from collections.abc import Iterable
from typing import Any

from .expressions import compile_expression
from .lambdas import compile_lambda
from .operators import Operation

__all__ = ["Operation", "compile_expression", "compile_lambda", "sum_products"]


def sum_products(left: Iterable[Any], right: Iterable[Any]) -> Any:
    return sum(left_value * right_value for left_value, right_value in zip(left, right))
