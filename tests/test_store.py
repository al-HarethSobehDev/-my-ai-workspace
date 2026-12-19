"""Tests for the persistence layer (in-memory + SQLite)."""

from __future__ import annotations

import pytest

from ai_workspace.errors import NotFoundError
from ai_workspace.memory.store import InMemoryStore, SQLiteStore, build_store
from ai_workspace.schemas import Message


@pytest.fixture(params=["memory", "sqlite"])
def store(request, tmp_path):
    if request.param == "memory":
        return InMemoryStore()
    return SQLiteStore(tmp_path / "test.db")


@pytest.mark.asyncio
async def test_create_get_update_delete_session(store):
    session = await store.create_session(provider="mock", model="mock-1")
    assert await store.list_sessions() == [session]

    detail = await store.get_session(session.id)
    assert detail.messages == []

    updated = await store.update_session(session.id, title="Renamed", model="mock-2")
    assert updated.title == "Renamed" and updated.model == "mock-2"

    await store.delete_session(session.id)
    with pytest.raises(NotFoundError):
        await store.get_session(session.id)


@pytest.mark.asyncio
async def test_append_message_autotitle(store):
    session = await store.create_session()
    await store.append_message(session.id, Message(role="user", content="Hello world"))
    detail = await store.get_session(session.id)
    assert len(detail.messages) == 1
    assert detail.title.startswith("Hello world")


@pytest.mark.asyncio
async def test_tool_call_roundtrip_sqlite(tmp_path):
    store = SQLiteStore(tmp_path / "db.sqlite")
    session = await store.create_session()
    msg = Message(role="assistant", content="x", tool_call_id="call_1", name="calculator")
    await store.append_message(session.id, msg)
    detail = await store.get_session(session.id)
    assert detail.messages[0].tool_call_id == "call_1"
    await store.close()


def test_build_store_factory(tmp_path):
    class S:
        database_url = "memory://"

    assert isinstance(build_store(S()), InMemoryStore)

    class T:
        database_url = f"sqlite:///{tmp_path / 'x.db'}"

    assert isinstance(build_store(T()), SQLiteStore)
