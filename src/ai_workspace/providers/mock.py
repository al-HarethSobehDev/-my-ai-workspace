"""Deterministic offline provider used for demos, tests and local development.

It understands a few lightweight commands so the full agent + tool loop can be
exercised without any API key:

* ``/echo <text>``      → repeats the text
* ``!time``             → calls the ``current_time`` tool
* ``!calc <expr>``      → calls the ``calculator`` tool
* ``!search <query>``   → calls the ``web_search`` tool (offline demo)
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import Any

from ..schemas import ChatResponse, Message, ToolCall, Usage
from .base import LLMProvider


class MockProvider(LLMProvider):
    name = "mock"
    description = "Offline deterministic provider (no API key needed) for demos and tests"

    @property
    def default_model(self) -> str:
        return "mock-1"

    @property
    def base_url(self) -> str | None:
        return None

    def _decide(self, messages: list[Message], tools: list[dict[str, Any]] | None) -> ChatResponse:
        last = messages[-1] if messages else Message(role="user", content="")
        model = "mock-1"

        # Tool result already returned → produce a final answer.
        if last.role == "tool":
            call_name = next(
                (m.metadata.get("tool_name") for m in reversed(messages) if m.role == "tool"), None
            )
            answer = (
                last.content
                if call_name == "calculator"
                else f"Tool `{call_name or 'tool'}` returned: {last.content}"
            )
            return ChatResponse(
                content=answer,
                model=model,
                provider=self.name,
                finish_reason="stop",
                usage=Usage(prompt_tokens=12, completion_tokens=max(1, len(last.content) // 4)),
            )

        prompt = last.content.strip()
        available = {t.get("function", {}).get("name") for t in (tools or [])}

        if prompt.startswith("!time") and "current_time" in available:
            return ChatResponse(
                content="",
                model=model,
                provider=self.name,
                finish_reason="tool_calls",
                tool_calls=[ToolCall(name="current_time", arguments={})],
            )
        calc_match = re.match(r"^!calc\s+(.+)$", prompt)
        if calc_match and "calculator" in available:
            return ChatResponse(
                content="",
                model=model,
                provider=self.name,
                finish_reason="tool_calls",
                tool_calls=[ToolCall(name="calculator", arguments={"expression": calc_match.group(1)})],
            )
        search_match = re.match(r"^!search\s+(.+)$", prompt)
        if search_match and "web_search" in available:
            return ChatResponse(
                content="",
                model=model,
                provider=self.name,
                finish_reason="tool_calls",
                tool_calls=[ToolCall(name="web_search", arguments={"query": search_match.group(1)})],
            )

        if prompt.startswith("/echo "):
            reply = prompt[len("/echo ") :]
        elif prompt.startswith("!time"):
            reply = "The current_time tool is not available in this session."
        elif prompt == "":
            reply = "How can I help you today?"
        else:
            reply = (
                f"[mock:{model}] I received: {prompt!r}. "
                "Configure a real provider (OpenAI, Anthropic, Groq or Ollama) for full responses. "
                "Try `!time`, `!calc 2+2*10` or `!search <query>` to exercise tools."
            )
        return ChatResponse(
            content=reply,
            model=model,
            provider=self.name,
            finish_reason="stop",
            usage=Usage(prompt_tokens=8, completion_tokens=max(1, len(reply) // 4)),
        )

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResponse:
        return self._decide(messages, tools)

    async def stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]:
        response = self._decide(messages, tools)
        for token in re.findall(r"\S+\s*", response.content):
            await asyncio.sleep(0)
            yield token
