"""End-to-end tests for the HTTP API."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health(client):
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["default_provider"] == "mock"


@pytest.mark.asyncio
async def test_providers_and_tools(client):
    res = await client.get("/api/v1/providers")
    assert res.status_code == 200
    names = {p["name"] for p in res.json()}
    assert "mock" in names and "openai" in names

    catalog = await client.get("/api/v1/providers/catalog")
    assert catalog.status_code == 200
    assert any(p["name"] == "mock" and p["configured"] for p in catalog.json())

    tools = await client.get("/api/v1/tools")
    assert tools.status_code == 200
    tool_names = {t["name"] for t in tools.json()}
    assert {"calculator", "current_time", "web_search"} <= tool_names


@pytest.mark.asyncio
async def test_sessions_crud(client):
    created = await client.post("/api/v1/sessions", json={"title": "My chat"})
    assert created.status_code == 201
    sid = created.json()["id"]

    listed = await client.get("/api/v1/sessions")
    assert listed.status_code == 200
    assert any(s["id"] == sid for s in listed.json())

    got = await client.get(f"/api/v1/sessions/{sid}")
    assert got.status_code == 200
    assert got.json()["title"] == "My chat"

    patched = await client.patch(f"/api/v1/sessions/{sid}", json={"title": "Renamed"})
    assert patched.status_code == 200
    assert patched.json()["title"] == "Renamed"

    cleared = await client.post(f"/api/v1/sessions/{sid}/clear")
    assert cleared.status_code == 204

    deleted = await client.delete(f"/api/v1/sessions/{sid}")
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/sessions/{sid}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_chat_endpoint_roundtrip(client):
    res = await client.post("/api/v1/chat", json={"message": "!calc 2+2*10", "provider": "mock"})
    assert res.status_code == 200
    body = res.json()
    assert body["content"].strip() == "22"
    assert body["steps"] >= 2
    sid = body["session_id"]

    detail = await client.get(f"/api/v1/sessions/{sid}")
    roles = [m["role"] for m in detail.json()["messages"]]
    assert roles == ["user", "assistant", "tool", "assistant"]


@pytest.mark.asyncio
async def test_chat_validation_error(client):
    res = await client.post("/api/v1/chat", json={"message": ""})
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_chat_unknown_provider_returns_domain_error(client):
    res = await client.post("/api/v1/chat", json={"message": "hello", "provider": "nope"})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "provider_not_configured"


@pytest.mark.asyncio
async def test_chat_stream_sse(client):
    res = await client.post("/api/v1/chat/stream", json={"message": "/echo hello stream"})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    body = res.text
    assert "event: token" in body
    assert "event: done" in body
    assert "hello" in body


@pytest.mark.asyncio
async def test_root_serves_web_ui(client):
    res = await client.get("/")
    assert res.status_code == 200
    assert "AI Workspace" in res.text
