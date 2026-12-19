"""Application service: coordinates sessions, agent, providers and tools."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from ..config import Settings
from ..memory.store import ConversationStore
from ..providers.registry import ProviderRegistry
from ..schemas import (
    ChatReply,
    ChatRequest,
    Message,
    ProviderInfo,
    Session,
    SessionDetail,
    Usage,
)
from ..tools import build_default_registry
from ..tools.base import ToolRegistry
from .agent import Agent

logger = logging.getLogger(__name__)


class ChatService:
    """High-level orchestration used by the REST API and the CLI."""

    def __init__(
        self,
        settings: Settings,
        store: ConversationStore,
        registry: ProviderRegistry | None = None,
        tools: ToolRegistry | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.registry = registry or ProviderRegistry(settings)
        self.tools = tools or build_default_registry(settings)

    # ── sessions ───────────────────────────────────────────────────
    async def create_session(
        self,
        *,
        title: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> Session:
        resolved = self.registry.get(provider)  # validates provider name/config
        return await self.store.create_session(
            title=title,
            provider=resolved.name,
            model=model or resolved.default_model,
            system_prompt=system_prompt,
        )

    async def get_session(self, session_id: str) -> SessionDetail:
        return await self.store.get_session(session_id)

    async def list_sessions(self, *, limit: int = 50, offset: int = 0) -> list[Session]:
        return await self.store.list_sessions(limit=limit, offset=offset)

    async def delete_session(self, session_id: str) -> None:
        await self.store.delete_session(session_id)

    async def clear_session(self, session_id: str) -> None:
        await self.store.clear_messages(session_id)

    # ── chat ───────────────────────────────────────────────────────
    async def chat(self, request: ChatRequest) -> ChatReply:
        detail = await self._resolve_session(request)
        provider = self.registry.get(request.provider or detail.provider)
        model = request.model or detail.model or provider.default_model

        history = list(detail.messages)
        history.append(Message(role="user", content=request.message))
        await self.store.append_message(detail.id, history[-1])

        agent = Agent(provider, self.tools, self.settings)
        response, new_messages, steps = await agent.run(
            history,
            model=model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            system_prompt=request.system_prompt or detail.system_prompt,
            use_tools=request.use_tools,
        )

        for msg in new_messages:
            await self.store.append_message(detail.id, msg)

        # Persist the model/provider actually used when it changed.
        if detail.provider != provider.name or detail.model != model:
            await self.store.update_session(detail.id, provider=provider.name, model=model)

        all_calls = [call for msg in new_messages for call in msg.tool_calls]
        return ChatReply(
            session_id=detail.id,
            provider=provider.name,
            model=response.model or model,
            content=response.content,
            finish_reason=response.finish_reason,
            steps=steps,
            tool_calls=all_calls,
            usage=response.usage or Usage(),
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterator[str]:
        """Yield text chunks (SSE payloads are ``{"delta": "..."}`` JSON)."""
        import json

        detail = await self._resolve_session(request)
        provider = self.registry.get(request.provider or detail.provider)
        model = request.model or detail.model or provider.default_model

        history = list(detail.messages)
        user_message = Message(role="user", content=request.message)
        history.append(user_message)
        await self.store.append_message(detail.id, user_message)

        agent = Agent(provider, self.tools, self.settings)
        collected = []
        try:
            async for chunk in agent.stream(
                history,
                model=model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                system_prompt=request.system_prompt or detail.system_prompt,
            ):
                collected.append(chunk)
                yield json.dumps({"delta": chunk}, ensure_ascii=False)
        finally:
            content = "".join(collected)
            if content:
                await self.store.append_message(
                    detail.id, Message(role="assistant", content=content)
                )
            if detail.provider != provider.name or detail.model != model:
                await self.store.update_session(detail.id, provider=provider.name, model=model)

    async def _resolve_session(self, request: ChatRequest) -> SessionDetail:
        if request.session_id:
            return await self.store.get_session(request.session_id)
        session = await self.create_session(
            provider=request.provider,
            model=request.model,
            system_prompt=request.system_prompt,
        )
        return SessionDetail(**session.model_dump(), messages=[])

    # ── metadata ───────────────────────────────────────────────────
    def providers(self) -> list[ProviderInfo]:
        return self.registry.info()

    async def provider_catalog(self) -> list[dict[str, object]]:
        return await self.registry.catalog()

    def tool_info(self) -> list[dict[str, object]]:
        return self.tools.info()

    async def close(self) -> None:
        await self.registry.close()
        await self.store.close()
