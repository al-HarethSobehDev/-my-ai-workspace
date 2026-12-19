"""Anthropic Messages API provider."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..errors import ProviderError, ProviderNotConfiguredError, RateLimitError
from ..schemas import ChatResponse, Message, Usage
from .base import LLMProvider, normalize_tool_calls

logger = logging.getLogger(__name__)

ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    description = "Anthropic Claude models (Messages API)"

    def __init__(self, settings) -> None:
        super().__init__(settings)
        self._client: httpx.AsyncClient | None = None

    @property
    def api_key(self) -> str:
        key = self.settings.anthropic_api_key
        return key.get_secret_value() if key else ""

    @property
    def base_url(self) -> str:
        return self.settings.anthropic_base_url.rstrip("/")

    @property
    def default_model(self) -> str:
        return self.settings.anthropic_model

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _client_instance(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.settings.request_timeout,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": ANTHROPIC_VERSION,
                    "content-type": "application/json",
                },
            )
        return self._client

    # ── payload builders ───────────────────────────────────────────
    def _split_system(self, messages: list[Message]) -> tuple[str | None, list[dict[str, Any]]]:
        system_parts: list[str] = []
        converted: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "system":
                if msg.content:
                    system_parts.append(msg.content)
                continue
            if msg.role == "tool":
                converted.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.tool_call_id or "",
                                "content": msg.content,
                            }
                        ],
                    }
                )
                continue
            if msg.role == "assistant" and msg.tool_calls:
                blocks: list[dict[str, Any]] = []
                if msg.content:
                    blocks.append({"type": "text", "text": msg.content})
                for call in msg.tool_calls:
                    blocks.append(
                        {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
                    )
                converted.append({"role": "assistant", "content": blocks})
                continue
            converted.append({"role": msg.role, "content": msg.content})
        system = "\n\n".join(system_parts) if system_parts else None
        return system, converted

    @staticmethod
    def _convert_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        if not tools:
            return None
        converted = []
        for tool in tools:
            fn = tool.get("function", tool)
            converted.append(
                {
                    "name": fn.get("name", ""),
                    "description": fn.get("description", ""),
                    "input_schema": fn.get("parameters", {"type": "object", "properties": {}}),
                }
            )
        return converted

    def _build_payload(
        self,
        messages: list[Message],
        *,
        model: str | None,
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        system, converted = self._split_system(messages)
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": converted,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            payload["system"] = system
        anthropic_tools = self._convert_tools(tools)
        if anthropic_tools:
            payload["tools"] = anthropic_tools
        return payload

    # ── request handling ───────────────────────────────────────────
    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResponse:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "Provider 'anthropic' is not configured. Set AIW_ANTHROPIC_API_KEY."
            )
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=tools
        )
        client = self._client_instance()
        try:
            response = await client.post("/messages", json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Provider 'anthropic' request failed: {exc}") from exc

        if response.status_code == 429:
            raise RateLimitError(
                "Provider 'anthropic' rate limit exceeded.",
                details={"status_code": response.status_code},
            )
        if response.status_code >= 400:
            raise ProviderError(
                f"Provider 'anthropic' returned {response.status_code}.",
                details={"status_code": response.status_code, "body": response.text[:500]},
            )

        data = response.json()
        text_parts: list[str] = []
        raw_tool_calls: list[dict[str, Any]] = []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                raw_tool_calls.append(
                    {"id": block.get("id"), "name": block.get("name"), "arguments": block.get("input", {})}
                )
        usage = data.get("usage") or {}
        return ChatResponse(
            content="".join(text_parts),
            model=data.get("model") or payload["model"],
            provider=self.name,
            tool_calls=normalize_tool_calls(raw_tool_calls),
            finish_reason=data.get("stop_reason") or "stop",
            usage=Usage(
                prompt_tokens=int(usage.get("input_tokens") or 0),
                completion_tokens=int(usage.get("output_tokens") or 0),
            ),
        )

    async def stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "Provider 'anthropic' is not configured. Set AIW_ANTHROPIC_API_KEY."
            )
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=None
        )
        payload["stream"] = True
        client = self._client_instance()
        try:
            async with client.stream("POST", "/messages", json=payload) as response:
                if response.status_code == 429:
                    await response.aread()
                    raise RateLimitError(
                        "Provider 'anthropic' rate limit exceeded.",
                        details={"status_code": response.status_code},
                    )
                if response.status_code >= 400:
                    body = await response.aread()
                    raise ProviderError(
                        f"Provider 'anthropic' returned {response.status_code}.",
                        details={
                            "status_code": response.status_code,
                            "body": body.decode("utf-8", errors="ignore")[:500],
                        },
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("type") == "text_delta" and delta.get("text"):
                            yield delta["text"]
        except httpx.HTTPError as exc:
            raise ProviderError(f"Provider 'anthropic' stream failed: {exc}") from exc

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
