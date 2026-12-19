"""OpenAI-compatible chat completions provider (OpenAI, Groq, vLLM, …)."""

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


class OpenAICompatibleProvider(LLMProvider):
    """Provider speaking the OpenAI ``/chat/completions`` protocol."""

    name = "openai"
    description = "OpenAI and any OpenAI-compatible endpoint (Groq, vLLM, LM Studio, …)"

    def __init__(self, settings, *, name: str | None = None, description: str | None = None) -> None:
        super().__init__(settings)
        if name:
            self.name = name
        if description:
            self.description = description
        self._client: httpx.AsyncClient | None = None

    # ── configuration helpers ──────────────────────────────────────
    @property
    def api_key(self) -> str:
        return getattr(self.settings, f"{self.name}_api_key", None) and getattr(
            self.settings, f"{self.name}_api_key"
        ).get_secret_value() or ""

    @property
    def _base_url(self) -> str:
        return getattr(self.settings, f"{self.name}_base_url", self.settings.openai_base_url).rstrip("/")

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def default_model(self) -> str:
        return getattr(self.settings, f"{self.name}_model", self.settings.openai_model)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _client_instance(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self.settings.request_timeout,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    # ── payload builders ───────────────────────────────────────────
    def _to_wire_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        wire: list[dict[str, Any]] = []
        for msg in messages:
            if msg.role == "tool":
                wire.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id or "",
                        "content": msg.content,
                    }
                )
            elif msg.role == "assistant" and msg.tool_calls:
                wire.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": [
                            {
                                "id": call.id,
                                "type": "function",
                                "function": {
                                    "name": call.name,
                                    "arguments": json.dumps(call.arguments, ensure_ascii=False),
                                },
                            }
                            for call in msg.tool_calls
                        ],
                    }
                )
            else:
                wire.append({"role": msg.role, "content": msg.content})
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
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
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
                f"Provider '{self.name}' is not configured. Set AIW_{self.name.upper()}_API_KEY."
            )
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=tools
        )
        client = self._client_instance()
        try:
            response = await client.post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:  # network-level failure
            raise ProviderError(f"Provider '{self.name}' request failed: {exc}") from exc

        if response.status_code == 429:
            raise RateLimitError(
                f"Provider '{self.name}' rate limit exceeded.",
                details={"status_code": response.status_code},
            )
        if response.status_code >= 400:
            raise ProviderError(
                f"Provider '{self.name}' returned {response.status_code}.",
                details={"status_code": response.status_code, "body": response.text[:500]},
            )

        data = response.json()
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        raw_tool_calls = []
        for call in message.get("tool_calls") or []:
            fn = call.get("function") or {}
            raw_tool_calls.append(
                {
                    "id": call.get("id"),
                    "name": fn.get("name"),
                    "arguments": fn.get("arguments", "{}"),
                }
            )
        usage = data.get("usage") or {}
        return ChatResponse(
            content=message.get("content") or "",
            model=data.get("model") or payload["model"],
            provider=self.name,
            tool_calls=normalize_tool_calls(raw_tool_calls),
            finish_reason=choice.get("finish_reason") or "stop",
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
        if not self.configured:
            raise ProviderNotConfiguredError(
                f"Provider '{self.name}' is not configured. Set AIW_{self.name.upper()}_API_KEY."
            )
        payload = self._build_payload(
            messages, model=model, temperature=temperature, max_tokens=max_tokens, tools=None
        )
        payload["stream"] = True
        client = self._client_instance()
        try:
            async with client.stream("POST", "/chat/completions", json=payload) as response:
                if response.status_code == 429:
                    await response.aread()
                    raise RateLimitError(
                        f"Provider '{self.name}' rate limit exceeded.",
                        details={"status_code": response.status_code},
                    )
                if response.status_code >= 400:
                    body = await response.aread()
                    raise ProviderError(
                        f"Provider '{self.name}' returned {response.status_code}.",
                        details={
                            "status_code": response.status_code,
                            "body": body.decode("utf-8", errors="ignore")[:500],
                        },
                    )
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = ((event.get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if delta:
                        yield delta
        except httpx.HTTPError as exc:
            raise ProviderError(f"Provider '{self.name}' stream failed: {exc}") from exc

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
