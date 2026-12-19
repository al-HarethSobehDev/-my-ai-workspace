"""Tests for provider registry, mock provider and agent loop."""

from __future__ import annotations

import pytest

from ai_workspace.errors import ProviderNotConfiguredError
from ai_workspace.providers.base import normalize_tool_calls, with_retries
from ai_workspace.providers.mock import MockProvider
from ai_workspace.providers.registry import ProviderRegistry
from ai_workspace.schemas import Message, ToolCall


def test_registry_lists_providers(settings):
    registry = ProviderRegistry(settings)
    names = registry.names()
    assert {"mock", "openai", "anthropic", "ollama", "groq"} <= set(names)
    infos = {p.name: p for p in registry.info()}
    assert infos["mock"].configured is True
    assert infos["openai"].configured is False


def test_registry_unknown_provider(settings):
    registry = ProviderRegistry(settings)
    with pytest.raises(ProviderNotConfiguredError):
        registry.get("does-not-exist")


def test_registry_unconfigured_provider(settings):
    registry = ProviderRegistry(settings)
    with pytest.raises(ProviderNotConfiguredError):
        registry.get("openai")


@pytest.mark.asyncio
async def test_mock_provider_echo_and_time(settings):
    provider = MockProvider(settings)
    response = await provider.chat([Message(role="user", content="/echo hi")])
    assert response.content == "hi"

    tools = [{"type": "function", "function": {"name": "current_time"}}]
    response = await provider.chat([Message(role="user", content="!time")], tools=tools)
    assert response.tool_calls[0].name == "current_time"


@pytest.mark.asyncio
async def test_mock_provider_stream(settings):
    provider = MockProvider(settings)
    chunks = [c async for c in provider.stream([Message(role="user", content="/echo a b c")])]
    assert "".join(chunks).strip() == "a b c"


def test_normalize_tool_calls_from_json_string():
    calls = normalize_tool_calls(
        [{"id": "1", "name": "calculator", "arguments": '{"expression": "1+1"}'}]
    )
    assert calls == [ToolCall(id="1", name="calculator", arguments={"expression": "1+1"})]


@pytest.mark.asyncio
async def test_with_retries_retries_then_succeeds():
    attempts = 0

    async def flaky():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            from ai_workspace.errors import ProviderError

            raise ProviderError("boom", details={"status_code": 503})
        return "ok"

    assert await with_retries(flaky, retries=3, base_delay=0.001) == "ok"
    assert attempts == 3
