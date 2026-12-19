"""Tests for the built-in tools."""

from __future__ import annotations

import pytest

from ai_workspace.errors import ToolError, ToolNotFoundError
from ai_workspace.tools import ToolRegistry
from ai_workspace.tools.builtin import CalculatorTool, CurrentTimeTool, WebSearchTool, safe_eval
from ai_workspace.tools.files import ListFilesTool, ReadFileTool, WorkspaceFS, WriteFileTool


def test_safe_eval_arithmetic():
    assert safe_eval("2 + 3 * 4") == 14
    assert safe_eval("(2 + 3) * 4") == 20
    assert safe_eval("2 ^ 3") == 8
    assert safe_eval("10 / 4") == 2.5


def test_safe_eval_rejects_code():
    with pytest.raises(ToolError):
        safe_eval("__import__('os').system('ls')")


@pytest.mark.asyncio
async def test_calculator_tool():
    tool = CalculatorTool()
    assert await tool.run(expression="6 * 7") == "42"
    assert await tool.run(expression="1 / 4") == "0.25"


@pytest.mark.asyncio
async def test_calculator_empty_expression():
    with pytest.raises(ToolError):
        await CalculatorTool().run(expression="   ")


@pytest.mark.asyncio
async def test_current_time_tool():
    result = await CurrentTimeTool().run()
    assert "UTC" in result
    assert "20" in result


@pytest.mark.asyncio
async def test_web_search_demo():
    result = await WebSearchTool().run(query="fastapi")
    assert "fastapi" in result.lower()


@pytest.mark.asyncio
async def test_registry_execute_and_errors():
    registry = ToolRegistry()
    registry.register(CalculatorTool())
    assert await registry.execute("calculator", {"expression": "1+1"}) == "2"
    with pytest.raises(ToolNotFoundError):
        await registry.execute("nope", {})


def test_tool_schema_shape():
    schema = CalculatorTool().to_openai_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "calculator"
    assert "expression" in schema["function"]["parameters"]["properties"]


def test_workspace_fs_blocks_traversal(tmp_path):
    fs = WorkspaceFS(tmp_path / "ws")
    with pytest.raises(ToolError):
        fs.resolve("../../etc/passwd")


@pytest.mark.asyncio
async def test_file_tools_roundtrip(tmp_path):
    fs = WorkspaceFS(tmp_path / "ws")
    writer = WriteFileTool(fs)
    reader = ReadFileTool(fs)
    lister = ListFilesTool(fs)

    assert "Wrote" in await writer.run(path="notes/hello.txt", content="مرحبا بالعالم")
    assert await reader.run(path="notes/hello.txt") == "مرحبا بالعالم"
    listing = await lister.run(path="notes")
    assert "hello.txt" in listing
