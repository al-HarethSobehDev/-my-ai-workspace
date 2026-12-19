"""Built-in tools: calculator, clock, and a demo web search."""

from __future__ import annotations

import ast
import operator
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote_plus

from ..errors import ToolError
from .base import Tool

# Allowed AST nodes for the calculator (no eval of arbitrary code).
_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS: dict[type[ast.unaryop], Any] = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def safe_eval(expression: str) -> float:
    """Evaluate an arithmetic expression safely."""
    try:
        node = ast.parse(expression.replace("^", "**"), mode="eval")
    except SyntaxError as exc:
        raise ToolError(f"Invalid expression: {expression!r}") from exc

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, int | float):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN_OPS:
            left, right = _eval(n.left), _eval(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > 1000:
                raise ToolError("Exponent too large.")
            return float(_BIN_OPS[type(n.op)](left, right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UNARY_OPS:
            return float(_UNARY_OPS[type(n.op)](_eval(n.operand)))
        raise ToolError(f"Unsupported element in expression: {type(n).__name__}")

    return _eval(node)


class CalculatorTool(Tool):
    name = "calculator"
    description = "Evaluate a mathematical expression (supports + - * / // % ** and parentheses)."
    parameters = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "Arithmetic expression, e.g. '2 + 3 * (10 - 4)'",
            }
        },
        "required": ["expression"],
    }

    async def run(self, expression: str = "", **_: Any) -> str:
        if not expression.strip():
            raise ToolError("Expression is empty.")
        value = safe_eval(expression)
        return f"{value:g}" if value != int(value) else str(int(value))


class CurrentTimeTool(Tool):
    name = "current_time"
    description = "Return the current UTC date and time in ISO-8601 format."
    parameters = {"type": "object", "properties": {}, "required": []}

    async def run(self, **_: Any) -> str:
        now = datetime.now(UTC)
        return now.strftime("%Y-%m-%d %H:%M:%S UTC (%A)")


class WebSearchTool(Tool):
    """Offline demo search tool (returns curated results, no network calls)."""

    name = "web_search"
    description = "Search the web for information about a query (demo mode returns offline results)."
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to search for"},
            "max_results": {"type": "integer", "description": "Number of results (1-5)"},
        },
        "required": ["query"],
    }

    async def run(self, query: str = "", max_results: int = 3, **_: Any) -> str:
        if not query.strip():
            raise ToolError("Query is empty.")
        limit = max(1, min(int(max_results or 3), 5))
        search_url = f"https://duckduckgo.com/?q={quote_plus(query)}"
        lines = [f"Offline demo search results for: {query} (limit={limit})"]
        for i in range(1, limit + 1):
            lines.append(
                f"{i}. Result {i} related to {query!r} — "
                f"open the search to view live results: {search_url}"
            )
        lines.append("Note: connect a real search API for live web results.")
        return "\n".join(lines)
