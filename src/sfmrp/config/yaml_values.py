from pathlib import Path
from typing import Any

import yaml


class Pairs(list[tuple[Any, Any]]):
    pass


class _PairsLoader(yaml.SafeLoader):
    pass


def _construct_pairs(loader: yaml.SafeLoader, node: yaml.MappingNode) -> Pairs:
    return Pairs(
        (loader.construct_object(key, deep=True), loader.construct_object(value, deep=True))
        for key, value in node.value
    )


_PairsLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_pairs)


def load_yaml(path: Path) -> Any:
    return yaml.load(path.read_text(), Loader=_PairsLoader)


def to_plain(value: Any) -> Any:
    match value:
        case Pairs():
            return {key: to_plain(item) for key, item in value}
        case list():
            return [to_plain(item) for item in value]
        case _:
            return value


def mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, Pairs):
        raise ValueError(f"{label} must be a mapping")
    result = {}
    for key, item in value:
        if not isinstance(key, str):
            raise ValueError(f"{label} keys must be strings")
        if key in result:
            raise ValueError(f"duplicate {label} key {key!r}")
        result[key] = item
    return result


def sequence(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list) or isinstance(value, Pairs):
        raise ValueError(f"{label} must be a sequence")
    return value


def text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def validate_keys(label: str, options: dict[str, Any], required: set[str], optional: set[str]) -> None:
    if unknown := options.keys() - (required | optional):
        raise ValueError(f"unknown {label} keys: {sorted(unknown)}")
    if missing := required - options.keys():
        raise ValueError(f"missing {label} keys: {sorted(missing)}")
