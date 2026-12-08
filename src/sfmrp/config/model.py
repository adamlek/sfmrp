from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RowExpression:
    source: str
    evaluate: Callable[..., Any]


@dataclass(frozen=True)
class Grouping:
    key: RowExpression
    value: RowExpression


@dataclass(frozen=True)
class Step:
    kind: str
    func: Callable[..., Any]
    source: str
    target: str | None = None
    initial: Any = 0
    when: RowExpression | None = None
    grouping: Grouping | None = None


@dataclass(frozen=True)
class Spec:
    datafile: Path
    steps: tuple[Step, ...]
    output: Path | None = None
