"""Built-in tool set and registry factory."""

from __future__ import annotations

from ..config import Settings
from .base import FunctionTool, Tool, ToolRegistry
from .builtin import CalculatorTool, CurrentTimeTool, WebSearchTool
from .files import ListFilesTool, ReadFileTool, WorkspaceFS, WriteFileTool

__all__ = [
    "CalculatorTool",
    "CurrentTimeTool",
    "FunctionTool",
    "ListFilesTool",
    "ReadFileTool",
    "Tool",
    "ToolRegistry",
    "WebSearchTool",
    "WorkspaceFS",
    "WriteFileTool",
    "build_default_registry",
]


def build_default_registry(settings: Settings) -> ToolRegistry:
    """Create a registry populated with the built-in tools."""
    registry = ToolRegistry()
    registry.register(CalculatorTool())
    registry.register(CurrentTimeTool())
    registry.register(WebSearchTool())

    if settings.tools_enabled:
        fs = WorkspaceFS(settings.data_dir / "workspace")
        registry.register(ListFilesTool(fs))
        registry.register(ReadFileTool(fs))
        registry.register(WriteFileTool(fs))
    return registry
