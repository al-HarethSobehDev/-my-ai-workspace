"""Sandboxed file-system tools scoped to a workspace directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..errors import ToolError
from .base import Tool


class WorkspaceFS:
    """Path-safe wrapper around a workspace root directory."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_path: str) -> Path:
        if not relative_path or relative_path.strip() in {".", "./"}:
            return self.root
        candidate = (self.root / relative_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ToolError(f"Path escapes the workspace sandbox: {relative_path!r}") from exc
        return candidate


class ListFilesTool(Tool):
    name = "list_files"
    description = "List files and directories inside the workspace folder."
    parameters = {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Sub-directory (relative)"}},
        "required": [],
    }

    def __init__(self, fs: WorkspaceFS) -> None:
        self.fs = fs

    async def run(self, path: str = ".", **_: Any) -> str:
        target = self.fs.resolve(path)
        if not target.exists():
            raise ToolError(f"Path not found: {path}")
        if not target.is_dir():
            return f"{path} is a file ({target.stat().st_size} bytes)"
        entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name))
        lines = [f"{'DIR ' if e.is_dir() else 'FILE'} {e.name}" for e in entries]
        return "\n".join(lines) or "(empty directory)"


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read the contents of a text file inside the workspace folder."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to workspace"},
            "max_chars": {"type": "integer", "description": "Maximum characters to return"},
        },
        "required": ["path"],
    }

    def __init__(self, fs: WorkspaceFS) -> None:
        self.fs = fs

    async def run(self, path: str = "", max_chars: int = 4000, **_: Any) -> str:
        if not path:
            raise ToolError("path is required")
        target = self.fs.resolve(path)
        if not target.is_file():
            raise ToolError(f"File not found: {path}")
        limit = max(1, min(int(max_chars or 4000), 20_000))
        content = target.read_text(encoding="utf-8", errors="replace")
        if len(content) > limit:
            return content[:limit] + f"\n… [truncated at {limit} chars]"
        return content


class WriteFileTool(Tool):
    name = "write_file"
    description = "Create or overwrite a text file inside the workspace folder."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to workspace"},
            "content": {"type": "string", "description": "Text content to write"},
        },
        "required": ["path", "content"],
    }

    def __init__(self, fs: WorkspaceFS) -> None:
        self.fs = fs

    async def run(self, path: str = "", content: str = "", **_: Any) -> str:
        if not path:
            raise ToolError("path is required")
        target = self.fs.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to {path}"
