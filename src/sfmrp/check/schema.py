from dataclasses import dataclass, field
from itertools import islice

from sfmrp.pipeline.jsonl import Record


MISSING = "<missing>"
SCHEMA_SAMPLE_SIZE = 100

type Schema = dict[str, frozenset[str]]


@dataclass
class RecordStats:
    count: int = 0
    types: dict[str, set[str]] = field(default_factory=dict)
    presence: dict[str, int] = field(default_factory=dict)

    def observe(self, record: Record) -> None:
        self.count += 1
        if self.count <= SCHEMA_SAMPLE_SIZE:
            for name, value in record.items():
                self.types.setdefault(name, set()).add(type_name(value))
                self.presence[name] = self.presence.get(name, 0) + 1

    def schema(self) -> Schema:
        sampled = min(self.count, SCHEMA_SAMPLE_SIZE)
        return {
            name: frozenset(types if self.presence[name] == sampled else types | {MISSING})
            for name, types in self.types.items()
        }


def type_name(value: object, depth: int = 0) -> str:
    name = type(value).__name__
    if depth >= 4:
        return name
    match value:
        case list() | tuple() if value:
            types = frozenset(type_name(item, depth + 1) for item in islice(value, SCHEMA_SAMPLE_SIZE))
            return f"{name}[{format_types(types)}]"
        case dict() if value:
            items = tuple(islice(value.items(), SCHEMA_SAMPLE_SIZE))
            keys = frozenset(type_name(key, depth + 1) for key, _ in items)
            values = frozenset(type_name(item, depth + 1) for _, item in items)
            return f"dict[{format_types(keys)}, {format_types(values)}]"
        case _:
            return name


def format_types(types: frozenset[str]) -> str:
    return " | ".join(sorted(types)) if types else "?"


def format_schema(schema: Schema) -> str:
    return ", ".join(f"{field}: {format_types(types)}" for field, types in schema.items()) or "(empty)"
