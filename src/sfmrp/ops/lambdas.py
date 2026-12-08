import ast

from .operators import Operation, match_operator_call


def compile_lambda(source: str) -> Operation:
    expression = ast.parse(source.strip(), filename="<pipeline lambda>", mode="eval")
    if not isinstance(expression.body, ast.Lambda):
        raise ValueError("expected a lambda expression")

    code = compile(expression, "<pipeline lambda>", "eval")
    native = _native_operation(expression.body)
    return native if native is not None else eval(code, {})


def _native_operation(expression: ast.Lambda) -> Operation | None:
    arguments = expression.args
    if arguments.defaults or arguments.kwonlyargs or arguments.vararg or arguments.kwarg:
        return None

    parameters = tuple(arg.arg for arg in (*arguments.posonlyargs, *arguments.args))
    if (call := match_operator_call(expression.body)) is not None:
        operation, operands = call
        if operands == parameters:
            return operation
    return None
