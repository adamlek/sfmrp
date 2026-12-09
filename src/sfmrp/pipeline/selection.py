from sfmrp.config.model import Selection
from sfmrp.field_lookup import SelectedFields, select_field

from .jsonl import Record


def select_row(record: Record, selection: Selection | None) -> Record:
    if selection is None:
        return record
    fields = SelectedFields()
    for name, field in selection:
        if isinstance(field, str) and field in record:
            fields[name] = record[field]
        else:
            fields[name] = select_field(record, field)
    return fields
