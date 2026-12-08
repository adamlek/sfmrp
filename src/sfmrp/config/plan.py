import json
from collections.abc import Iterator

from .model import Spec, Step


def format_plan(spec: Spec) -> Iterator[str]:
    yield f"Data: {spec.datafile}"
    yield "Steps"
    yield from (f"  {position}. {format_step(step)}" for position, step in enumerate(spec.steps, start=1))


def format_step(step: Step) -> str:
    if step.kind == "reduce":
        initial = json.dumps(step.initial, default=str)
        grouping = ""
        if step.grouping is not None:
            grouping = f" by=`{step.grouping.key.source}` value=`{step.grouping.value.source}`"
        return f"reduce into={step.target}{grouping} initial={initial} update=`{step.source}`"
    if step.kind == "keep":
        return f"keep when `{step.source}`"
    if step.kind == "write":
        return f"write {step.source}" if step.source else "write empty records"
    condition = f" when `{step.when.source}`" if step.when else ""
    return f"set-var {step.target} to `{step.source}`{condition}"
