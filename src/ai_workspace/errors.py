"""Domain exception hierarchy for the AI Workspace platform."""

from __future__ import annotations


class AIWorkspaceError(Exception):
    """Base class for every error raised by the application."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: object | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {"code": self.code, "message": self.message}
        if self.details is not None:
            payload["details"] = self.details
        return payload


class ConfigurationError(AIWorkspaceError):
    status_code = 500
    code = "configuration_error"


class ProviderError(AIWorkspaceError):
    status_code = 502
    code = "provider_error"


class ProviderNotConfiguredError(ProviderError):
    status_code = 400
    code = "provider_not_configured"


class RateLimitError(ProviderError):
    status_code = 429
    code = "rate_limited"


class NotFoundError(AIWorkspaceError):
    status_code = 404
    code = "not_found"


class ValidationError(AIWorkspaceError):
    status_code = 422
    code = "validation_error"


class ToolError(AIWorkspaceError):
    status_code = 400
    code = "tool_error"


class ToolNotFoundError(ToolError):
    status_code = 404
    code = "tool_not_found"
