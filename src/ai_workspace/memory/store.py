"""Persistence layer for sessions and messages.

Two interchangeable back-ends are provided:

* :class:`InMemoryStore` – fast, volatile, ideal for tests.
* :class:`SQLiteStore` – durable, file-backed, no external dependencies.

Both implement the same async :class:`ConversationStore` protocol.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..errors import NotFoundError, ValidationError
from ..schemas import Message, Session, SessionDetail, utcnow

logger = logging.getLogger(__name__)


class ConversationStore(ABC):
    """Abstract async storage for chat sessions."""

    @abstractmethod
    async def create_session(
        self,
        *,
        title: str | None = None,
        provider: str = "mock",
        model: str = "mock-1",
        system_prompt: str | None = None,
    ) -> Session: ...

    @abstractmethod
    async def get_session(self, session_id: str) -> SessionDetail: ...

    @abstractmethod
    async def list_sessions(self, *, limit: int = 50, offset: int = 0) -> list[Session]: ...

    @abstractmethod
    async def update_session(
        self,
        session_id: str,
        *,
        title: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> Session: ...

    @abstractmethod
    async def delete_session(self, session_id: str) -> None: ...

    @abstractmethod
    async def append_message(self, session_id: str, message: Message) -> Message: ...

    @abstractmethod
    async def clear_messages(self, session_id: str) -> None: ...

    async def close(self) -> None:  # pragma: no cover - optional
        """Release resources (overridden by stores that hold connections)."""


class InMemoryStore(ConversationStore):
    """Dictionary-based store (volatile)."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._messages: dict[str, list[Message]] = {}
        self._lock = asyncio.Lock()

    async def create_session(
        self,
        *,
        title: str | None = None,
        provider: str = "mock",
        model: str = "mock-1",
        system_prompt: str | None = None,
    ) -> Session:
        async with self._lock:
            session = Session(
                title=title or "New chat",
                provider=provider,
                model=model,
                system_prompt=system_prompt,
            )
            self._sessions[session.id] = session
            self._messages[session.id] = []
            return session

    async def get_session(self, session_id: str) -> SessionDetail:
        session = self._sessions.get(session_id)
        if session is None:
            raise NotFoundError(f"Session '{session_id}' not found.")
        return SessionDetail(**session.model_dump(), messages=list(self._messages[session_id]))

    async def list_sessions(self, *, limit: int = 50, offset: int = 0) -> list[Session]:
        items = sorted(self._sessions.values(), key=lambda s: s.updated_at, reverse=True)
        return items[offset : offset + limit]

    async def update_session(
        self,
        session_id: str,
        *,
        title: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> Session:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            if title is not None:
                session.title = title
            if provider is not None:
                session.provider = provider
            if model is not None:
                session.model = model
            if system_prompt is not None:
                session.system_prompt = system_prompt
            session.updated_at = utcnow()
            return session

    async def delete_session(self, session_id: str) -> None:
        async with self._lock:
            if session_id not in self._sessions:
                raise NotFoundError(f"Session '{session_id}' not found.")
            self._sessions.pop(session_id, None)
            self._messages.pop(session_id, None)

    async def append_message(self, session_id: str, message: Message) -> Message:
        async with self._lock:
            if session_id not in self._sessions:
                raise NotFoundError(f"Session '{session_id}' not found.")
            self._messages[session_id].append(message)
            session = self._sessions[session_id]
            session.updated_at = utcnow()
            if session.title == "New chat" and message.role == "user":
                session.title = message.content[:60].strip() or "New chat"
            return message

    async def clear_messages(self, session_id: str) -> None:
        async with self._lock:
            if session_id not in self._messages:
                raise NotFoundError(f"Session '{session_id}' not found.")
            self._messages[session_id] = []


class SQLiteStore(ConversationStore):
    """Durable SQLite store using the stdlib driver in a worker thread."""

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        provider TEXT NOT NULL,
        model TEXT NOT NULL,
        system_prompt TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        metadata TEXT NOT NULL DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        tool_calls TEXT NOT NULL DEFAULT '[]',
        tool_call_id TEXT,
        name TEXT,
        created_at TEXT NOT NULL,
        metadata TEXT NOT NULL DEFAULT '{}'
    );
    CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(self.SCHEMA)
        self._conn.commit()
        self._lock = asyncio.Lock()

    # ── internal helpers ───────────────────────────────────────────
    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._conn:
            return self._conn.execute(sql, params)

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> Session:
        return Session(
            id=row["id"],
            title=row["title"],
            provider=row["provider"],
            model=row["model"],
            system_prompt=row["system_prompt"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            metadata=json.loads(row["metadata"] or "{}"),
        )

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> Message:
        return Message(
            role=row["role"],
            content=row["content"],
            tool_calls=json.loads(row["tool_calls"] or "[]"),
            tool_call_id=row["tool_call_id"],
            name=row["name"],
            created_at=datetime.fromisoformat(row["created_at"]),
            metadata=json.loads(row["metadata"] or "{}"),
        )

    # ── public API ─────────────────────────────────────────────────
    async def create_session(
        self,
        *,
        title: str | None = None,
        provider: str = "mock",
        model: str = "mock-1",
        system_prompt: str | None = None,
    ) -> Session:
        session = Session(
            title=title or "New chat",
            provider=provider,
            model=model,
            system_prompt=system_prompt,
        )
        async with self._lock:
            await asyncio.to_thread(
                self._execute,
                "INSERT INTO sessions (id, title, provider, model, system_prompt, "
                "created_at, updated_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session.id,
                    session.title,
                    session.provider,
                    session.model,
                    session.system_prompt,
                    session.created_at.isoformat(),
                    session.updated_at.isoformat(),
                    json.dumps(session.metadata),
                ),
            )
        return session

    async def get_session(self, session_id: str) -> SessionDetail:
        async with self._lock:
            row = await asyncio.to_thread(
                lambda: self._conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            )
            if row is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            rows = await asyncio.to_thread(
                lambda: self._conn.execute(
                    "SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)
                ).fetchall()
            )
        session = self._row_to_session(row)
        return SessionDetail(**session.model_dump(), messages=[self._row_to_message(r) for r in rows])

    async def list_sessions(self, *, limit: int = 50, offset: int = 0) -> list[Session]:
        async with self._lock:
            rows = await asyncio.to_thread(
                lambda: self._conn.execute(
                    "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ? OFFSET ?", (limit, offset)
                ).fetchall()
            )
        return [self._row_to_session(r) for r in rows]

    async def update_session(
        self,
        session_id: str,
        *,
        title: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> Session:
        async with self._lock:
            row = await asyncio.to_thread(
                lambda: self._conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            )
            if row is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            session = self._row_to_session(row)
            if title is not None:
                session.title = title
            if provider is not None:
                session.provider = provider
            if model is not None:
                session.model = model
            if system_prompt is not None:
                session.system_prompt = system_prompt
            session.updated_at = utcnow()
            await asyncio.to_thread(
                self._execute,
                "UPDATE sessions SET title=?, provider=?, model=?, system_prompt=?, updated_at=? WHERE id=?",
                (
                    session.title,
                    session.provider,
                    session.model,
                    session.system_prompt,
                    session.updated_at.isoformat(),
                    session_id,
                ),
            )
        return session

    async def delete_session(self, session_id: str) -> None:
        async with self._lock:
            row = await asyncio.to_thread(
                lambda: self._conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
            )
            if row is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            await asyncio.to_thread(self._execute, "DELETE FROM sessions WHERE id = ?", (session_id,))

    async def append_message(self, session_id: str, message: Message) -> Message:
        async with self._lock:
            row = await asyncio.to_thread(
                lambda: self._conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            )
            if row is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            session = self._row_to_session(row)
            new_title = session.title
            if session.title == "New chat" and message.role == "user":
                new_title = message.content[:60].strip() or "New chat"
            updated_at = utcnow()
            await asyncio.to_thread(
                self._execute,
                "INSERT INTO messages (session_id, role, content, tool_calls, tool_call_id, "
                "name, created_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    message.role,
                    message.content,
                    json.dumps([c.model_dump() for c in message.tool_calls]),
                    message.tool_call_id,
                    message.name,
                    message.created_at.isoformat(),
                    json.dumps(message.metadata),
                ),
            )
            await asyncio.to_thread(
                self._execute,
                "UPDATE sessions SET title=?, updated_at=? WHERE id=?",
                (new_title, updated_at.isoformat(), session_id),
            )
        return message

    async def clear_messages(self, session_id: str) -> None:
        async with self._lock:
            row = await asyncio.to_thread(
                lambda: self._conn.execute("SELECT id FROM sessions WHERE id = ?", (session_id,)).fetchone()
            )
            if row is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            await asyncio.to_thread(
                self._execute, "DELETE FROM messages WHERE session_id = ?", (session_id,)
            )

    async def close(self) -> None:
        self._conn.close()


def build_store(settings: Any) -> ConversationStore:
    """Factory: pick a store backend from settings.

    ``AIW_DATABASE_URL`` supports ``memory://`` and ``sqlite:///path/to.db``.
    """
    url = str(getattr(settings, "database_url", "memory://")).strip()
    if url in {"memory://", "memory", ":memory:"}:
        return InMemoryStore()
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        if path == ":memory:":
            return InMemoryStore()
        return SQLiteStore(path)
    if url.startswith("sqlite"):
        # e.g. sqlite+aiosqlite:///data/x.db — extract the file path
        path = url.split(":///", 1)[-1]
        if path and path != ":memory:" and not path.startswith("file:"):
            return SQLiteStore(path)
    raise ValidationError(
        f"Unsupported database URL: {url!r}. Use 'memory://' or 'sqlite:///<path>'."
    )


__all__ = ["ConversationStore", "InMemoryStore", "SQLiteStore", "build_store", "UTC"]
