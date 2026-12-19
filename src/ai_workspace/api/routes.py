"""REST + SSE endpoints for the AI Workspace API."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from .. import __version__
from ..config import Settings
from ..core.service import ChatService
from ..schemas import (
    ChatReply,
    ChatRequest,
    HealthResponse,
    ProviderInfo,
    Session,
    SessionDetail,
    ToolInfo,
)
from .deps import get_service, get_settings

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Health & metadata ──────────────────────────────────────────────
@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health(
    settings: Settings = Depends(get_settings),
    service: ChatService = Depends(get_service),
) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        environment=settings.environment,
        default_provider=settings.default_provider,
        providers=service.registry.names(),
    )


@router.get("/providers", response_model=list[ProviderInfo], tags=["system"])
async def list_providers(service: ChatService = Depends(get_service)) -> list[ProviderInfo]:
    return service.providers()


@router.get("/providers/catalog", tags=["system"])
async def providers_catalog(service: ChatService = Depends(get_service)) -> list[dict[str, object]]:
    return await service.provider_catalog()


@router.get("/tools", response_model=list[ToolInfo], tags=["system"])
async def list_tools(service: ChatService = Depends(get_service)) -> list[ToolInfo]:
    return [ToolInfo(**tool) for tool in service.tool_info()]


# ── Sessions ───────────────────────────────────────────────────────
@router.post("/sessions", response_model=Session, status_code=201, tags=["sessions"])
async def create_session(
    payload: dict[str, Any] | None = None,
    service: ChatService = Depends(get_service),
) -> Session:
    payload = payload or {}
    return await service.create_session(
        title=payload.get("title"),
        provider=payload.get("provider"),
        model=payload.get("model"),
        system_prompt=payload.get("system_prompt"),
    )


@router.get("/sessions", response_model=list[Session], tags=["sessions"])
async def list_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: ChatService = Depends(get_service),
) -> list[Session]:
    return await service.list_sessions(limit=limit, offset=offset)


@router.get("/sessions/{session_id}", response_model=SessionDetail, tags=["sessions"])
async def get_session(session_id: str, service: ChatService = Depends(get_service)) -> SessionDetail:
    return await service.get_session(session_id)


@router.patch("/sessions/{session_id}", response_model=Session, tags=["sessions"])
async def update_session(
    session_id: str,
    payload: dict[str, Any],
    service: ChatService = Depends(get_service),
) -> Session:
    return await service.store.update_session(
        session_id,
        title=payload.get("title"),
        provider=payload.get("provider"),
        model=payload.get("model"),
        system_prompt=payload.get("system_prompt"),
    )


@router.delete("/sessions/{session_id}", status_code=204, tags=["sessions"])
async def delete_session(session_id: str, service: ChatService = Depends(get_service)) -> None:
    await service.delete_session(session_id)


@router.post("/sessions/{session_id}/clear", status_code=204, tags=["sessions"])
async def clear_session(session_id: str, service: ChatService = Depends(get_service)) -> None:
    await service.clear_session(session_id)


# ── Chat ───────────────────────────────────────────────────────────
@router.post("/chat", response_model=ChatReply, tags=["chat"])
async def chat(request: ChatRequest, service: ChatService = Depends(get_service)) -> ChatReply:
    return await service.chat(request)


@router.post("/chat/stream", tags=["chat"])
async def chat_stream(request: ChatRequest, service: ChatService = Depends(get_service)):
    async def event_generator():
        try:
            yield "event: start\ndata: {\"status\": \"ok\"}\n\n"
            async for payload in service.stream_chat(request):
                yield f"event: token\ndata: {payload}\n\n"
            yield "event: done\ndata: {\"status\": \"done\"}\n\n"
        except Exception as exc:  # noqa: BLE001 - surface errors to the SSE client
            logger.exception("streaming failed")
            error = json.dumps({"error": str(exc)}, ensure_ascii=False)
            yield f"event: error\ndata: {error}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
