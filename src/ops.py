"""Translate trusted pipeline lambdas to callables for positional arguments.

Translate once at configuration load time. Recognize expression shapes that
have a direct equivalent in `operator` and use normal Python for other lambdas.

A future executor could run independent map or filter batches in processes when
the caller declares the operation pure and the inputs and results serializable.
It should reconstruct operations from source once per worker, limit the number
of pending batches, and emit results in input order.
The syntax alone cannot establish purity, since even operators can invoke user
code. Keep reductions sequential unless the caller supplies an identity and an
associative merge that preserves the reduction's semantics.
"""

import ast
import builtins
import operator
from collections.abc import Callable, Iterable
from typing import Any

type Operation = Callable[..., Any]

_UNARY: dict[type[ast.unaryop], Operation] = {
    ast.Invert: operator.invert,
    ast.Not: operator.not_,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_BINARY: dict[type[ast.operator], Operation] = {
    ast.Add: operator.add,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.LShift: operator.lshift,
    ast.MatMult: operator.matmul,
    ast.Mod: operator.mod,
    ast.Mult: operator.mul,
    ast.Pow: operator.pow,
    ast.RShift: operator.rshift,
    ast.Sub: operator.sub,
}

_COMPARISONS: dict[type[ast.cmpop], Operation] = {
    ast.Eq: operator.eq,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.NotEq: operator.ne,
}


def sum_products(left: Iterable[Any], right: Iterable[Any]) -> Any:
    """Sum pairwise products, stopping when either input is exhausted."""
    return sum(left_value * right_value for left_value, right_value in zip(left, right))


def _operator_call(body: ast.expr) -> tuple[Operation, tuple[str, ...]] | None:
    match body:
        case ast.UnaryOp(op=operation, operand=ast.Name(id=name)):
            return _UNARY[type(operation)], (name,)
        case ast.BinOp(
            left=ast.Name(id=left), op=operation, right=ast.Name(id=right)
        ):
            return _BINARY[type(operation)], (left, right)
        case ast.Compare(
            left=ast.Name(id=left), ops=[operation], comparators=[ast.Name(id=right)]
        ):
            if comparison := _COMPARISONS.get(type(operation)):
                return comparison, (left, right)
        case ast.Subscript(value=ast.Name(id=name), slice=ast.Name(id=key)):
            return operator.getitem, (name, key)
        case ast.Subscript(value=ast.Name(id=name), slice=ast.Constant(value=key)):
            return operator.itemgetter(key), (name,)
        case ast.Attribute(value=ast.Name(id=name), attr=attribute):
            return operator.attrgetter(attribute), (name,)
    return None


def _native_operation(expression: ast.Lambda) -> Operation | None:
    arguments = expression.args
    if arguments.defaults or arguments.kwonlyargs or arguments.vararg or arguments.kwarg:
        return None

    parameters = tuple(arg.arg for arg in (*arguments.posonlyargs, *arguments.args))
    if (call := _operator_call(expression.body)) is not None:
        operation, operands = call
        if operands == parameters:
            return operation
    return None


def compile_lambda(source: str) -> Operation:
    """Translate a trusted lambda for the pipeline's positional call interface.

    This has the same trust requirements as evaluating the original lambda.
    """
    expression = ast.parse(source.strip(), filename="<pipeline lambda>", mode="eval")
    if not isinstance(expression.body, ast.Lambda):
        raise ValueError("expected a lambda expression")

    # Compilation also validates parameter definitions before we lower the body.
    code = compile(expression, "<pipeline lambda>", "eval")
    native = _native_operation(expression.body)
    return native if native is not None else eval(code, {})


class _ExpressionScope(dict[str, Any]):
    """Resolve fields on demand, including inside comprehensions and generators."""

    def __init__(self, names: dict[str, Any], row: dict[str, Any], **context: Any) -> None:
        super().__init__(names, row=row, **context)
        self.row = row

    def __missing__(self, name: str) -> Any:
        if name in vars(builtins):
            return vars(builtins)[name]
        return self.row[name]


def compile_expression(
    source: str, functions: dict[str, Operation], *, reducer: bool = False, grouped: bool = False,
) -> Operation:
    """Compile a trusted expression with the context its step supplies."""
    filename = "<pipeline expression>"
    expression = ast.parse(source, filename=filename, mode="eval")
    code = compile(expression, filename, "eval")
    globals_ = {"__builtins__": vars(builtins), **functions}
    if grouped:
        return lambda acc, value, row: eval(code, _ExpressionScope(globals_, row=row, acc=acc, value=value))

    reserved = {"row", *globals_, *vars(builtins)}
    if reducer:
        reserved.add("acc")

    if (call := _operator_call(expression.body)) is not None:
        operation, operands = call
        if reserved.isdisjoint(operands):
            get_operands = operator.itemgetter(*operands)

            def evaluate_native(row: dict[str, Any]) -> Any:
                try:
                    values = get_operands(row)
                except KeyError as exc:
                    name = exc.args[0]
                    raise NameError(f"name {name!r} is not defined", name=name) from None
                return operation(values) if len(operands) == 1 else operation(*values)

            if reducer:
                return lambda acc, row: evaluate_native(row)
            return evaluate_native

    if reducer:
        return lambda acc, row: eval(code, _ExpressionScope(globals_, row=row, acc=acc))
    return lambda row: eval(code, _ExpressionScope(globals_, row=row))
