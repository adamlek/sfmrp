from collections.abc import Iterator
from typing import Any

type FieldPath = tuple[str | int, ...]
type Container = dict[Any, Any] | list[Any]


def read_path(row: dict[str, Any], path: FieldPath, *, label: str | None = None) -> Any:
    value: Any = row
    try:
        for part in path:
            segment = str(part)
            if isinstance(value, dict):
                value = value[segment]
            elif isinstance(value, list) and segment.isascii() and segment.isdecimal():
                value = value[int(segment)]
            else:
                raise KeyError(part)
    except (IndexError, KeyError, ValueError):
        raise KeyError(f"field path {label or format_path(path)!r} was not found") from None
    return value


def walk_fields(row: dict[str, Any]) -> Iterator[tuple[str, FieldPath, Any]]:
    ancestors = {id(row)}
    pending: list[tuple[FieldPath, Container, Iterator[tuple[Any, Any]]]] = [((), row, iter(row.items()))]
    while pending:
        parent, container, children = pending[-1]
        child = next(children, None)
        if child is None:
            ancestors.remove(id(container))
            pending.pop()
            continue
        key, value = child
        path = (*parent, key if isinstance(container, list) else str(key))
        if isinstance(key, str):
            yield key, path, value
        if isinstance(value, (dict, list)) and id(value) not in ancestors:
            ancestors.add(id(value))
            items = value.items() if isinstance(value, dict) else enumerate(value)
            pending.append((path, value, iter(items)))


def format_path(path: FieldPath) -> str:
    return ".".join(repr(part) if isinstance(part, str) and ("." in part or not part) else str(part) for part in path)
