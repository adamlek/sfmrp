import ast
import builtins
import operator
from collections.abc import Iterator
from symtable import SymbolTable, symtable
from typing import Any

from sfmrp.field_lookup import lookup_name

from .operators import Operation, match_operator_call


def referenced_fields(source: str, functions: dict[str, Operation]) -> tuple[str, ...]:
    scope = symtable(source, "<pipeline expression>", "eval")
    known = {*vars(builtins), *functions}
    return tuple(dict.fromkeys(name for name in _global_references(scope) if name not in known))


def _global_references(scope: SymbolTable) -> Iterator[str]:
    for symbol in scope.get_symbols():
        if symbol.is_referenced() and symbol.is_global() and not symbol.is_local():
            yield symbol.get_name()
    for child in scope.get_children():
        yield from _global_references(child)


def compile_context_expression(source: str, functions: dict[str, Operation]) -> Operation:
    code = compile(source, "<pipeline expression>", "eval")
    names = {"__builtins__": vars(builtins), **functions}
    return lambda **context: eval(code, {**names, **context})


def compile_expression(
    source: str, functions: dict[str, Operation], *, reducer: bool = False,
) -> Operation:
    filename = "<pipeline expression>"
    expression = ast.parse(source, filename=filename, mode="eval")
    code = compile(expression, filename, "eval")
    globals_ = {"__builtins__": vars(builtins), **functions}
    reserved = {"row", *globals_, *vars(builtins)}
    if reducer:
        reserved.add("accum")

    if (call := match_operator_call(expression.body)) is not None:
        operation, operands = call
        if reserved.isdisjoint(operands):
            get_operands = operator.itemgetter(*operands)

            def evaluate_native(row: dict[str, Any]) -> Any:
                try:
                    values = get_operands(row)
                except KeyError:
                    return operation(*(lookup_name(row, name) for name in operands))
                return operation(values) if len(operands) == 1 else operation(*values)

            if reducer:
                return lambda accum, row: evaluate_native(row)
            return evaluate_native

    if reducer:
        return lambda accum, row: eval(code, _ExpressionScope(globals_, row=row, accum=accum))
    return lambda row: eval(code, _ExpressionScope(globals_, row=row))


class _ExpressionScope(dict[str, Any]):

    def __init__(self, names: dict[str, Any], row: dict[str, Any], **context: Any) -> None:
        super().__init__(names, row=row, **context)
        self.row = row

    def __missing__(self, name: str) -> Any:
        if name in vars(builtins):
            return vars(builtins)[name]
        try:
            return self.row[name]
        except KeyError:
            return lookup_name(self.row, name)
