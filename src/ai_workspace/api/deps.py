"""FastAPI dependencies and application state wiring."""

from __future__ import annotations

from fastapi import Request

from ..config import Settings
from ..core.service import ChatService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_service(request: Request) -> ChatService:
    return request.app.state.service
