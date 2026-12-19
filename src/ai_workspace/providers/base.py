"""Provider contract and shared retry helpers."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Any

from ..config import Settings
from ..errors import ProviderError, RateLimitError
from ..schemas import ChatResponse, Message, ToolCall

logger = logging.getLogger(__name__)

# HTTP statuses that are safe to retry (transient upstream failures).
RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}


class LLMProvider(ABC):
    """Abstract interface every LLM provider must implement."""

    name: str = "base"
    description: str = ""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def default_model(self) -> str:
        raise NotImplementedError

    @property
    def base_url(self) -> str | None:
        return None

    @property
    def configured(self) -> bool:
        """Whether the provider has everything it needs to be called."""
        return True

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResponse:
        """Generate a response for the given conversation."""

    async def stream(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ):
        """Stream response text chunks.

        The default implementation falls back to a single non-streamed reply.
        Providers with native streaming support override this method.
        """
        response = await self.chat(
            messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
        )
        if response.content:
            yield response.content

    async def discover_models(self) -> list[str]:
        """Return the models actually available from this provider (if supported)."""
        return []

    async def close(self) -> None:  # pragma: no cover - optional cleanup hook
        """Release any resources held by the provider (default: nothing to do)."""


def normalize_tool_calls(raw_calls: list[Any] | None) -> list[ToolCall]:
    """Normalize provider-specific tool call payloads into ``ToolCall`` objects."""
    calls: list[ToolCall] = []
    for raw in raw_calls or []:
        if isinstance(raw, ToolCall):
            calls.append(raw)
            continue
        if not isinstance(raw, dict):
            continue
        args = raw.get("arguments", raw.get("input", {}))
        if isinstance(args, str):
            import json

            try:
                args = json.loads(args) if args.strip() else {}
            except json.JSONDecodeError:
                args = {}
        calls.append(
            ToolCall(
                id=str(raw.get("id") or f"call_{len(calls)}"),
                name=str(raw.get("name") or ""),
                arguments=args if isinstance(args, dict) else {},
            )
        )
    return calls


async def with_retries(coro_factory, *, retries: int = 2, base_delay: float = 0.5):
    """Run an async factory with exponential backoff on transient errors."""
    attempt = 0
    while True:
        try:
            return await coro_factory()
        except (RateLimitError, ProviderError) as exc:
            if attempt >= retries or not _is_retryable(exc):
                raise
            delay = base_delay * (2**attempt)
            logger.warning("transient provider error (attempt %s/%s): %s", attempt + 1, retries + 1, exc)
            await asyncio.sleep(delay)
            attempt += 1


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, RateLimitError):
        return True
    details = getattr(exc, "details", None)
    if isinstance(details, dict):
        return details.get("status_code") in RETRYABLE_STATUSES
    return False
