"""Ollama local model provider (chat API)."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..errors import ProviderError
from ..schemas import ChatResponse, Message, Usage
from .base import LLMProvider, normalize_tool_calls

logger = logging.getLogger(__name__)


class OllamaProvider(LLMProvider):
    name = "ollama"
    description = "Local models served by Ollama (llama3.1, qwen2.5, mistral, …)"

    def __init__(self, settings) -> None:
        super().__init__(settings)
        self._client: httpx.AsyncClient | None = None

    @property
    def base_url(self) -> str:
        return self.settings.ollama_base_url.rstrip("/")

    @property
    def default_model(self) -> str:
        return self.settings.ollama_model

    @property
    def configured(self) -> bool:
        # Ollama is keyless: assume configured and report real availability
        # through `discover_models()` (the catalog endpoint probes it).
        return True

    async def discover_models(self) -> list[str]:
        """List models installed in the local Ollama instance (fast probe)."""
        try:
            client = self._client_instance()
            response = await client.get("/api/tags", timeout=1.5)
            if response.status_code >= 400:
                return []
            data = response.json()
        except Exception:  # noqa: BLE001 - probe must never fail the catalog
            return []
        models = []
        for item in data.get("models") or []:
            name = item.get("name") or item.get("model")
            if name:
                models.append(str(name))
        return sorted(models)

    def _client_instance(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(base_url=self.base_url, timeout=self.settings.request_timeout)
        return self._client

    def _to_wire_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        wire: list[dict[str, Any]] = []
        for msg in messages:
            item: dict[str, Any] = {"role": msg.role, "content": msg.content}
            if msg.role == "tool":
                item["role"] = "tool"
            if msg.role == "assistant" and msg.tool_calls:
                item["tool_calls"] = [
                    {"function": {"name": call.name, "arguments": call.arguments}}
                    for call in msg.tool_calls
                ]
            wire.append(item)
        return wire

    def _build_payload(
        self,
        messages: list[Message],
        *,
        model: str | None,
        temperature: float,
        max_tokens: int,
        tools: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": self._to_wire_messages(messages),
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if tools:
            payload["tools"] = tools
        return payload

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResponse:
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=tools
        )
        client = self._client_instance()
        try:
            response = await client.post("/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Provider 'ollama' request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"Provider 'ollama' returned {response.status_code}.",
                details={"status_code": response.status_code, "body": response.text[:500]},
            )
        data = response.json()
        message = data.get("message") or {}
        raw_tool_calls = [
            {"id": call.get("id"), "name": (call.get("function") or {}).get("name"),
             "arguments": (call.get("function") or {}).get("arguments", {})}
            for call in (message.get("tool_calls") or [])
        ]
        usage = data.get("usage") or {}
        return ChatResponse(
            content=message.get("content") or "",
            model=data.get("model") or payload["model"],
            provider=self.name,
            tool_calls=normalize_tool_calls(raw_tool_calls),
            finish_reason=data.get("done_reason") or "stop",
            usage=Usage(
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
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
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=None
        )
        payload["stream"] = True
        client = self._client_instance()
        try:
            async with client.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise ProviderError(
                        f"Provider 'ollama' returned {response.status_code}.",
                        details={
                            "status_code": response.status_code,
                            "body": body.decode("utf-8", errors="ignore")[:500],
                        },
                    )
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    chunk = (event.get("message") or {}).get("content")
                    if chunk:
                        yield chunk
        except httpx.HTTPError as exc:
            raise ProviderError(f"Provider 'ollama' stream failed: {exc}") from exc

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
