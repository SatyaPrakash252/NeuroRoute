"""NeuroRoute — Safe sandboxed calculator / expression evaluator tool node.

Uses Python's `ast` module with a strict whitelist of arithmetic operators and
math functions. NEVER calls `eval()` or `exec()`.
Also supports extracting simple math expressions from natural-language queries
when invoked as a tool node.
"""

from __future__ import annotations

import ast
import math
import operator
import re
import time
from typing import Any

from backend.core.types import DAGNode, NodeResult, NodeSignals, NodeStatus, NodeType, ProviderName

_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "pow": math.pow,
    "floor": math.floor,
    "ceil": math.ceil,
}

_MAX_POWER = 1000
_MAX_EXPRESSION_LEN = 256


class SafeEvalError(ValueError):
    """Raised when an expression contains disallowed syntax or overflows."""


def safe_eval_expr(expr: str) -> float | int:
    """Safely evaluate a mathematical expression using an AST whitelist."""
    expr = expr.strip()
    if not expr:
        raise SafeEvalError("Empty expression")
    if len(expr) > _MAX_EXPRESSION_LEN:
        raise SafeEvalError("Expression too long")

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise SafeEvalError(f"Invalid syntax: {exc}") from exc

    return _eval_node(tree.body)


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise SafeEvalError(f"Unsupported constant type: {type(node.value).__name__}")

    if isinstance(node, ast.BinOp):
        op_fn = _BINARY_OPS.get(type(node.op))
        if op_fn is None:
            raise SafeEvalError(f"Unsupported operator: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_POWER:
            raise SafeEvalError("Exponent too large")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise SafeEvalError("Division by zero")
        result = op_fn(left, right)
        if isinstance(result, (int, float)):
            return result
        raise SafeEvalError("Unexpected result type")

    if isinstance(node, ast.UnaryOp):
        uop_fn = _UNARY_OPS.get(type(node.op))
        if uop_fn is None:
            raise SafeEvalError(f"Unsupported unary operator: {type(node.op).__name__}")
        val = uop_fn(_eval_node(node.operand))
        if isinstance(val, (int, float)):
            return val
        raise SafeEvalError("Unexpected unary result type")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise SafeEvalError("Only named math functions allowed")
        fn = _SAFE_FUNCS.get(node.func.id)
        if fn is None:
            raise SafeEvalError(f"Disallowed function: {node.func.id}")
        if node.keywords:
            raise SafeEvalError("Keyword arguments not allowed")
        args = [_eval_node(a) for a in node.args]
        val = fn(*args)
        if isinstance(val, (int, float)):
            return val
        raise SafeEvalError("Unexpected function result type")

    raise SafeEvalError(f"Disallowed AST node: {type(node).__name__}")


_EXPR_EXTRACT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?(?:\s*[\+\-\*/\^]\s*[0-9]+(?:\.[0-9]+)?)+)")


def extract_expression(text: str) -> str | None:
    """Extract the first arithmetic expression from text, converting `^` to `**`."""
    match = _EXPR_EXTRACT_RE.search(text)
    if not match:
        return None
    return match.group(1).replace("^", "**")


async def run_tool_node(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Execute a tool node (safe calculator)."""
    start = time.monotonic()
    expr = str(node.config.get("expression", "")).strip()
    query = str(node.config.get("query", ""))

    if not expr and query:
        extracted = extract_expression(query)
        expr = extracted or ""

    if not expr:
        return NodeResult(
            id=node.id,
            type=NodeType.TOOL,
            status=NodeStatus.SKIPPED,
            latency_ms=(time.monotonic() - start) * 1000,
            provider=ProviderName.LOCAL,
            model_id="safe-calculator",
            error="No arithmetic expression found",
        )

    try:
        val = safe_eval_expr(expr)
        # Format cleanly (int if whole number)
        formatted = str(int(val)) if isinstance(val, float) and val.is_integer() else str(val)
        return NodeResult(
            id=node.id,
            type=NodeType.TOOL,
            status=NodeStatus.SUCCESS,
            latency_ms=(time.monotonic() - start) * 1000,
            output=f"{expr} = {formatted}",
            provider=ProviderName.LOCAL,
            model_id="safe-calculator",
            signals=NodeSignals(tool_match=1.0),
        )
    except SafeEvalError as exc:
        return NodeResult(
            id=node.id,
            type=NodeType.TOOL,
            status=NodeStatus.ERROR,
            latency_ms=(time.monotonic() - start) * 1000,
            provider=ProviderName.LOCAL,
            model_id="safe-calculator",
            error=str(exc),
        )
