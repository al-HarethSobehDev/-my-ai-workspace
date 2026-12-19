"""Application settings loaded from environment variables and `.env` files.

All settings use the ``AIW_`` prefix, e.g. ``AIW_DEFAULT_PROVIDER=openai``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the AI Workspace platform."""

    model_config = SettingsConfigDict(
        env_prefix="AIW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── Application ────────────────────────────────────────────────
    app_name: str = "AI Workspace"
    environment: str = "development"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "*"

    # ── Data & persistence ─────────────────────────────────────────
    data_dir: Path = Field(default=Path("data"))
    database_url: str = Field(default="sqlite+aiosqlite:///data/ai_workspace.db")
    max_history_messages: int = 40

    # ── Provider selection ─────────────────────────────────────────
    default_provider: str = "mock"
    default_model: str = "mock-1"
    request_timeout: float = 60.0
    max_retries: int = 2

    # ── Provider credentials ───────────────────────────────────────
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_model: str = "claude-3-5-sonnet-latest"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.1-8b-instant"

    # ── Agent behaviour ────────────────────────────────────────────
    agent_max_steps: int = 6
    tools_enabled: bool = True
    system_prompt: str = (
        "You are a helpful, accurate and concise AI assistant. "
        "Use tools when they help answer the user's question, and cite numbers and facts correctly."
    )

    # ── Validators ─────────────────────────────────────────────────
    @field_validator("default_provider")
    @classmethod
    def _normalize_provider(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper()

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a list; ``*`` allows every origin."""
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    """Return a cached ``Settings`` instance."""
    return Settings()
