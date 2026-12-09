import json
from collections.abc import Iterator

from sfmrp.field_lookup import FieldSelector

from .model import Spec, Step


def format_plan(spec: Spec) -> Iterator[str]:
    yield f"Data: {spec.datafile}"
    yield "Steps"
    yield from (f"  {position}. {format_step(step)}" for position, step in enumerate(spec.steps, start=1))


def format_step(step: Step) -> str:
    selection = _format_selection(step)
    if step.kind == "reduce":
        return f"reduce{selection} into={step.target} apply=`{step.source}`"
    if step.kind == "stats":
        if step.apply_to_field:
            if step.target is None:
                return f"stats{selection} apply {step.source}"
            return f"stats{selection} into={step.target} apply=`{step.source}`"
        starting_value = f"`{step.initial}`" if step.initial_factory is not None else json.dumps(step.initial, default=str)
        grouping = ""
        if step.grouping is not None:
            grouping = f" by=`{step.grouping.key.source}`"
        finish = f" finish=`{step.finish.source}`" if step.finish is not None else ""
        return f"stats{selection} into={step.target}{grouping} accum={starting_value} update=`{step.source}`{finish}"
    if step.kind == "filter":
        return f"filter{selection} where `{step.source}`"
    if step.kind == "map":
        outputs = step.source if step.target is None else f"{step.target!r} = `{step.source}`"
        return f"map{selection} apply {outputs}"
    if step.kind == "sort":
        order = "desc" if step.sort.descending else "asc"
        take = f" take={step.sort.take}" if step.sort.take is not None else ""
        return f"sort{selection} by=`{step.source}` order={order}{take}"
    if step.kind == "write":
        return f"write {step.source}" if step.source else "write empty records"
    raise ValueError(f"unknown step kind {step.kind!r}")


def _format_selection(step: Step) -> str:
    if step.selection is None:
        return ""
    names = ", ".join(_format_binding(name, field) for name, field in step.selection)
    return f" select=[{names}]"


def _format_binding(name: str, field: FieldSelector) -> str:
    if isinstance(field, tuple):
        return f"{name}={list(field)!r}"
    return name if name == field else f"{name}={field!r}"
