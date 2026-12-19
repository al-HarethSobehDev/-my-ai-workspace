"""Agentic chat loop: model ↔ tool execution."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from ..config import Settings
from ..errors import ToolError
from ..providers.base import LLMProvider, with_retries
from ..schemas import ChatResponse, Message, ToolCall, Usage
from ..tools.base import ToolRegistry

logger = logging.getLogger(__name__)


class Agent:
    """Runs the reasoning loop for a single chat turn.

    The loop asks the model for a response; while the model requests tool calls,
    the agent executes them, appends the results and asks again, up to
    ``settings.agent_max_steps`` iterations.
    """

    def __init__(
        self,
        provider: LLMProvider,
        tools: ToolRegistry,
        settings: Settings,
    ) -> None:
        self.provider = provider
        self.tools = tools
        self.settings = settings

    def _prepare_messages(
        self,
        history: list[Message],
        *,
        system_prompt: str | None,
    ) -> list[Message]:
        prepared: list[Message] = []
        system_text = system_prompt or self.settings.system_prompt
        if system_text and not any(m.role == "system" for m in history):
            prepared.append(Message(role="system", content=system_text))
        prepared.extend(history)
        # Trim oldest messages while keeping system + most recent context.
        limit = self.settings.max_history_messages
        if limit > 0 and len(prepared) > limit + 1:
            head = prepared[:1] if prepared[0].role == "system" else []
            tail = prepared[-(limit):]
            prepared = head + tail
        return prepared

    def _tool_schemas(self, use_tools: bool) -> list[dict[str, Any]] | None:
        if not use_tools or not self.settings.tools_enabled:
            return None
        schemas = self.tools.schemas()
        return schemas or None

    async def run(
        self,
        history: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        system_prompt: str | None = None,
        use_tools: bool = True,
        max_steps: int | None = None,
    ) -> tuple[ChatResponse, list[Message], int]:
        """Execute a full turn.

        Returns:
            ``(final_response, new_messages, steps)`` where ``new_messages`` are
            the assistant/tool messages produced during this turn.
        """
        messages = self._prepare_messages(history, system_prompt=system_prompt)
        tool_schemas = self._tool_schemas(use_tools)
        steps_limit = max(1, max_steps or self.settings.agent_max_steps)
        new_messages: list[Message] = []
        usage = Usage()
        last_response: ChatResponse | None = None

        for step in range(1, steps_limit + 1):
            response = await with_retries(
                lambda: self.provider.chat(
                    messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tool_schemas,
                ),
                retries=self.settings.max_retries,
            )
            usage.prompt_tokens += response.usage.prompt_tokens
            usage.completion_tokens += response.usage.completion_tokens
            last_response = response

            if not response.tool_calls or not tool_schemas:
                assistant = response.to_message()
                new_messages.append(assistant)
                response.usage = usage
                return response, new_messages, step

            # Record the assistant's tool-call message.
            assistant_msg = Message(
                role="assistant",
                content=response.content,
                tool_calls=response.tool_calls,
                metadata={"step": step},
            )
            messages.append(assistant_msg)
            new_messages.append(assistant_msg)

            for call in response.tool_calls:
                tool_output = await self._execute_tool(call)
                tool_msg = Message(
                    role="tool",
                    content=tool_output,
                    tool_call_id=call.id,
                    name=call.name,
                    metadata={"tool_name": call.name, "step": step},
                )
                messages.append(tool_msg)
                new_messages.append(tool_msg)

        # Step budget exhausted → return whatever we have with an explanatory note.
        final = last_response or ChatResponse(
            content="", model=model or self.provider.default_model, provider=self.provider.name
        )
        final.usage = usage
        final.content = (
            final.content
            or "I reached the maximum number of tool steps for this turn. "
            "Please refine your question or increase AIW_AGENT_MAX_STEPS."
        )
        final.finish_reason = "max_steps"
        return final, new_messages, steps_limit

    async def _execute_tool(self, call: ToolCall) -> str:
        try:
            return await self.tools.execute(call.name, call.arguments)
        except ToolError as exc:
            logger.warning("tool %s error: %s", call.name, exc)
            return json.dumps({"error": exc.message}, ensure_ascii=False)

    async def stream(
        self,
        history: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        system_prompt: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream assistant text chunks (tools are disabled in streaming mode)."""
        messages = self._prepare_messages(history, system_prompt=system_prompt)
        async for chunk in self.provider.stream(
            messages, model=model, temperature=temperature, max_tokens=max_tokens
        ):
            yield chunk
