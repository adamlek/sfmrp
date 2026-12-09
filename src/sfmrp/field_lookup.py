from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from difflib import SequenceMatcher
from heapq import nsmallest
from typing import Any

from .field_paths import FieldPath, format_path, read_path, walk_fields

_STRICT_LOOKUPS = ContextVar("strict_field_lookups", default=False)
_MIN_FUZZY_SCORE = 0.75
_FUZZY_AMBIGUITY_MARGIN = 0.05


type FieldSelector = str | FieldPath


class SelectedFields(dict[str, Any]):
    pass


@contextmanager
def check_field_lookups() -> Iterator[None]:
    token = _STRICT_LOOKUPS.set(True)
    try:
        yield
    finally:
        _STRICT_LOOKUPS.reset(token)


def select_field(row: dict[str, Any], selector: FieldSelector) -> Any:
    if isinstance(selector, str):
        try:
            return row[selector]
        except KeyError:
            if "." in selector:
                return read_path(row, tuple(selector.split(".")), label=selector)
            return _lookup_nested(row, selector)
    return read_path(row, selector)


def lookup_name(row: dict[str, Any], name: str) -> Any:
    if name in row:
        return row[name]
    return _lookup_nested(row, name)


def _lookup_nested(row: dict[str, Any], name: str) -> Any:
    message = f"name {name!r} is not defined"
    if isinstance(row, SelectedFields):
        raise NameError(message, name=name)

    exact = (Match(path, value) for key, path, value in walk_fields(row) if key == name)
    if match := _choose_match(name, exact):
        return match.value

    if match := _choose_match(name, _similar_fields(row, name)):
        return match.value
    raise NameError(message, name=name)


@dataclass(frozen=True)
class Match:
    path: FieldPath
    value: Any
    score: float = 1.0


def _choose_match(name: str, matches: Iterator[Match]) -> Match | None:
    if not _STRICT_LOOKUPS.get():
        return min(matches, key=_rank, default=None)
    candidates = nsmallest(5, matches, key=_rank)
    if not candidates:
        return None
    best = candidates[0]
    tied = [match for match in candidates if best.score - match.score <= _FUZZY_AMBIGUITY_MARGIN]
    if len(tied) > 1:
        paths = ", ".join(format_path(match.path) for match in tied)
        raise ValueError(f"ambiguous field {name!r}; candidate paths include {paths}")
    return best


def _rank(match: Match) -> tuple[float, int, tuple[tuple[bool, str | int], ...]]:
    path = tuple((isinstance(part, str), part) for part in match.path)
    return -match.score, len(match.path), path


def _similar_fields(row: dict[str, Any], name: str) -> Iterator[Match]:
    target = _normalize(name)
    if not target:
        return
    matcher = SequenceMatcher(None, "", target, autojunk=False)
    scores = {}
    for key, path, value in walk_fields(row):
        if key not in scores:
            matcher.set_seq1(_normalize(key))
            scores[key] = matcher.ratio()
        score = scores[key]
        if score >= _MIN_FUZZY_SCORE:
            yield Match(path, value, score)


def _normalize(name: str) -> str:
    return "".join(character for character in name.casefold() if character.isalnum())
