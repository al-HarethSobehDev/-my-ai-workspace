"""Provider registry: discovers, instantiates and caches providers."""

from __future__ import annotations

import logging

from ..config import Settings
from ..errors import ProviderError, ProviderNotConfiguredError
from ..schemas import ProviderInfo
from .anthropic import AnthropicProvider
from .base import LLMProvider
from .mock import MockProvider
from .ollama import OllamaProvider
from .openai_compatible import OpenAICompatibleProvider

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """Holds one instance per provider name and resolves the default."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._providers: dict[str, LLMProvider] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(MockProvider(self.settings))
        self.register(OpenAICompatibleProvider(self.settings, name="openai"))
        self.register(
            OpenAICompatibleProvider(
                self.settings,
                name="groq",
                description="Groq ultra-fast inference (OpenAI-compatible API)",
            )
        )
        self.register(AnthropicProvider(self.settings))
        self.register(OllamaProvider(self.settings))

    def register(self, provider: LLMProvider) -> None:
        self._providers[provider.name] = provider

    def names(self) -> list[str]:
        return sorted(self._providers)

    def get(self, name: str | None) -> LLMProvider:
        key = (name or self.settings.default_provider or "mock").strip().lower()
        provider = self._providers.get(key)
        if provider is None:
            raise ProviderNotConfiguredError(
                f"Unknown provider '{key}'. Available: {', '.join(self.names())}"
            )
        if not provider.configured and key != "mock":
            raise ProviderNotConfiguredError(
                f"Provider '{key}' is not configured. "
                f"Set AIW_{key.upper()}_API_KEY in your environment."
            )
        return provider

    def default(self) -> LLMProvider:
        return self.get(self.settings.default_provider)

    def info(self) -> list[ProviderInfo]:
        return [
            ProviderInfo(
                name=p.name,
                configured=p.configured,
                default_model=p.default_model,
                base_url=p.base_url,
                description=p.description,
            )
            for p in sorted(self._providers.values(), key=lambda p: p.name)
        ]

    async def catalog(self) -> list[dict[str, object]]:
        """Metadata for clients (web UI / CLI), including discovered models."""
        catalogue: list[dict[str, object]] = []
        for p in sorted(self._providers.values(), key=lambda x: x.name):
            models = _suggested_models(p.name)
            discovered: list[str] = []
            try:
                discovered = await p.discover_models()
            except Exception as exc:  # noqa: BLE001 - discovery is best-effort
                logger.debug("model discovery failed for %s: %s", p.name, exc)
            if discovered:
                models = discovered
            catalogue.append(
                {
                    "name": p.name,
                    "configured": p.configured,
                    "default_model": p.default_model,
                    "base_url": p.base_url,
                    "description": p.description,
                    "models": models,
                }
            )
        return catalogue

    async def close(self) -> None:
        for provider in self._providers.values():
            try:
                await provider.close()
            except Exception as exc:  # pragma: no cover - best-effort cleanup
                logger.warning("failed closing provider %s: %s", provider.name, exc)


def _suggested_models(name: str) -> list[str]:
    return {
        "openai": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"],
        "anthropic": ["claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
        "ollama": ["llama3.2", "qwen2.5:3b", "qwen2.5:1.5b", "mistral"],
        "groq": ["llama-3.1-8b-instant", "llama-3.3-70b-versatile", "mixtral-8x7b-32768"],
        "mock": ["mock-1"],
    }.get(name, [])


__all__ = ["ProviderRegistry", "LLMProvider", "ProviderError"]
