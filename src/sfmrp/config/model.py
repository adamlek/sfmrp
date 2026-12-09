from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sfmrp.field_lookup import FieldSelector

type Selection = tuple[tuple[str, FieldSelector], ...]


@dataclass(frozen=True)
class RowExpression:
    source: str
    evaluate: Callable[..., Any]


@dataclass(frozen=True)
class Grouping:
    key: RowExpression


@dataclass(frozen=True)
class SortOptions:
    descending: bool = False
    take: int | None = None


@dataclass(frozen=True)
class Step:
    kind: str
    func: Callable[..., Any]
    source: str
    target: str | None = None
    initial: Any = 0
    grouping: Grouping | None = None
    selection: Selection | None = None
    initial_factory: Callable[[], Any] | None = None
    finish: RowExpression | None = None
    sort: SortOptions = SortOptions()
    apply_to_field: bool = False


@dataclass(frozen=True)
class Spec:
    datafile: Path
    steps: tuple[Step, ...]
    output: Path | None = None

    def output_path(self, override: Path | None = None) -> Path | None:
        if override is not None:
            return override
        if self.steps and self.steps[-1].kind == "write":
            return self.output
        return None
