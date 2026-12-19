"""Pytest fixtures shared by the test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make `src/` importable without installing the package.
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_workspace.config import Settings  # noqa: E402
from ai_workspace.core.service import ChatService  # noqa: E402
from ai_workspace.memory.store import InMemoryStore  # noqa: E402


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        database_url="memory://",
        default_provider="mock",
        default_model="mock-1",
        environment="test",
    )


@pytest.fixture()
async def service(settings: Settings) -> ChatService:
    svc = ChatService(settings, InMemoryStore())
    yield svc
    await svc.close()


@pytest.fixture()
async def client(settings: Settings, service: ChatService):
    from httpx import ASGITransport, AsyncClient

    from ai_workspace.api.app import create_app

    app = create_app(settings=settings, service=service)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
