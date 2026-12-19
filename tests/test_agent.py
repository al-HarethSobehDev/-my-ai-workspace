"""Tests for the agent loop and chat service."""

from __future__ import annotations

import pytest

from ai_workspace.schemas import ChatRequest
from ai_workspace.tools.builtin import CalculatorTool, CurrentTimeTool, WebSearchTool


@pytest.mark.asyncio
async def test_agent_runs_tool_and_answers(service):
    session = await service.create_session()
    reply = await service.chat(
        ChatRequest(message="!calc 6 * 7", session_id=session.id, provider="mock")
    )
    assert reply.content.strip() == "42"
    assert reply.tool_calls and reply.tool_calls[0].name == "calculator"
    assert reply.steps >= 2

    detail = await service.get_session(session.id)
    roles = [m.role for m in detail.messages]
    assert roles == ["user", "assistant", "tool", "assistant"]


@pytest.mark.asyncio
async def test_agent_without_tools(service):
    session = await service.create_session()
    reply = await service.chat(
        ChatRequest(message="!calc 2 + 2", session_id=session.id, use_tools=False)
    )
    assert reply.steps == 1
    assert "mock-1" in reply.content


@pytest.mark.asyncio
async def test_chat_creates_session_when_missing(service):
    reply = await service.chat(ChatRequest(message="/echo hi"))
    assert reply.content == "hi"
    detail = await service.get_session(reply.session_id)
    assert detail.messages[0].content == "/echo hi"


@pytest.mark.asyncio
async def test_stream_chat_persists_assistant_message(service):
    session = await service.create_session()
    payloads = [
        p
        async for p in service.stream_chat(
            ChatRequest(message="/echo streaming works", session_id=session.id)
        )
    ]
    assert payloads
    import json

    joined = "".join(json.loads(p)["delta"] for p in payloads)
    assert joined.strip() == "streaming works"
    detail = await service.get_session(session.id)
    assert detail.messages[-1].role == "assistant"


def test_service_tool_listing(service):
    names = {t["name"] for t in service.tool_info()}
    assert {"calculator", "current_time", "web_search"} <= names
    assert service.tools.names()  # registry populated
    assert CalculatorTool.name == "calculator"
    assert CurrentTimeTool.name == "current_time"
    assert WebSearchTool.name == "web_search"


@pytest.mark.asyncio
async def test_agent_respects_max_steps(settings, service):
    session = await service.create_session()
    reply = await service.chat(
        ChatRequest(message="!time", session_id=session.id, provider="mock")
    )
    assert reply.finish_reason in {"stop", "max_steps"}
