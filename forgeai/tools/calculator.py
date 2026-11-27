"""Arithmetic over a whitelisted AST. Never calls eval()."""

from __future__ import annotations

import ast
import math
import operator

from pydantic import BaseModel, Field

from .registry import Tool, ToolContext, ToolError, register

_BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"round": round, "min": min, "max": max, "abs": abs, "sqrt": math.sqrt, "ceil": math.ceil,
          "floor": math.floor}


class CalculatorInput(BaseModel):
    expression: str = Field(..., max_length=200, description="Arithmetic expression, e.g. '12 * 4.5 + 3'")


def evaluate(expression: str) -> float:
    try:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
    except SyntaxError as exc:
        raise ToolError(f"not a valid expression: {expression!r}") from exc
    return _eval(tree.body)


def _eval(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ToolError("exponent too large")
        try:
            return _BINARY[type(node.op)](left, right)
        except ZeroDivisionError as exc:
            raise ToolError("division by zero") from exc
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS
            and not node.keywords):
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ToolError(f"unsupported element in expression: {ast.dump(node)[:60]}")


def _run(args: CalculatorInput, ctx: ToolContext) -> str:
    result = evaluate(args.expression)
    if isinstance(result, float):
        result = round(result, 6)
    return f"{args.expression} = {result}"


register(Tool(
    name="calculator",
    description="Evaluates an arithmetic expression (+ - * / % ** round min max abs sqrt ceil floor).",
    input_model=CalculatorInput,
    func=_run,
    use_when="the agent must compute totals, quantities, costs, prorated amounts, percentages or other arithmetic",
    capability_terms=("calculat", "total", "sum of", "multiply", "arithmetic", "compute"),
    trigger_terms=("calculat", "comput", "total", "cost", "sum", "quantit", "percent", "multiply", "prorat",
                   "accru", "how many", "how much", "price", "arithmetic", "estimate"),
))
