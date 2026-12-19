"""Pydantic schemas shared across providers, agent, API and CLI."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

Role = Literal["system", "user", "assistant", "tool"]


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class ToolCall(BaseModel):
    """A tool invocation requested by a model."""

    id: str = Field(default_factory=lambda: new_id("call"))
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """A single chat message, in a provider-agnostic format."""

    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def text(self) -> str:
        """Return the textual content of the message."""
        return self.content or ""


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class ChatResponse(BaseModel):
    """Normalized response returned by every provider."""

    content: str = ""
    model: str = ""
    provider: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str = "stop"
    usage: Usage = Field(default_factory=Usage)

    def to_message(self) -> Message:
        return Message(role="assistant", content=self.content, tool_calls=self.tool_calls)


# ── Session persistence ────────────────────────────────────────────


class Session(BaseModel):
    id: str = Field(default_factory=lambda: new_id("sess"))
    title: str = "New chat"
    provider: str = "mock"
    model: str = "mock-1"
    system_prompt: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionDetail(Session):
    messages: list[Message] = Field(default_factory=list)


# ── API request/response models ────────────────────────────────────


class ChatRequest(BaseModel):
    """Request body for ``POST /api/v1/chat``."""

    message: str = Field(min_length=1, max_length=32_000)
    session_id: str | None = None
    provider: str | None = None
    model: str | None = None
    system_prompt: str | None = None
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=32_000)
    use_tools: bool = True
    stream: bool = False


class ChatReply(BaseModel):
    """Response body for ``POST /api/v1/chat``."""

    session_id: str
    provider: str
    model: str
    content: str
    finish_reason: str = "stop"
    steps: int = 1
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)


class CreateSessionRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    provider: str | None = None
    model: str | None = None
    system_prompt: str | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    environment: str
    default_provider: str
    providers: list[str] = Field(default_factory=list)


class ProviderInfo(BaseModel):
    name: str
    configured: bool
    default_model: str
    base_url: str | None = None
    description: str = ""


class ToolInfo(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)
