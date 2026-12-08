import ast
import operator
from collections.abc import Callable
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


def match_operator_call(body: ast.expr) -> tuple[Operation, tuple[str, ...]] | None:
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
