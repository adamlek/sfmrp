import builtins
from keyword import iskeyword
from typing import Any

from sfmrp.field_lookup import FieldSelector

from .expressions import Functions
from .model import Selection
from .yaml_values import Pairs, mapping, sequence, text


def parse_selection(options: dict[str, Any], functions: Functions) -> Selection | None:
    if "select" not in options:
        return None
    selection = options["select"]
    if isinstance(selection, Pairs):
        bindings = tuple(
            (name, _parse_selector(field)) for name, field in mapping(selection, "select").items()
        )
    else:
        names = [text(field, "select field") for field in sequence(selection, "select")]
        bindings = tuple(zip(names, names))

    reserved = {"row", *functions, *vars(builtins)}
    seen = set()
    for name, _ in bindings:
        if not name.isidentifier() or iskeyword(name) or name in reserved:
            raise ValueError(f"invalid select name {name!r}; use an alias for the field")
        if name in seen:
            raise ValueError(f"duplicate select name {name!r}")
        seen.add(name)
    return bindings


def _parse_selector(value: Any) -> FieldSelector:
    if isinstance(value, list) and not isinstance(value, Pairs):
        if not value or any(type(part) not in (str, int) for part in value):
            raise ValueError("select path needs a nonempty list of keys or integer indices")
        return tuple(value)

    return text(value, "select field name or dotted path")
