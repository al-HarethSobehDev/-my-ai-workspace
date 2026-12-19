"""Command-line interface for AI Workspace (``aiw``)."""

from __future__ import annotations

import asyncio
import json

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .config import Settings, get_settings
from .core.service import ChatService
from .memory.store import build_store
from .schemas import ChatRequest

app = typer.Typer(
    name="aiw",
    help="AI Workspace — multi-provider AI assistant CLI.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _service() -> ChatService:
    settings = get_settings()
    return ChatService(settings, build_store(settings))


# ── ask: one-shot question ─────────────────────────────────────────
@app.command()
def ask(
    prompt: str = typer.Argument(..., help="Question or instruction"),
    provider: str | None = typer.Option(None, "--provider", "-p", help="Provider name"),
    model: str | None = typer.Option(None, "--model", "-m", help="Model name"),
    no_tools: bool = typer.Option(False, "--no-tools", help="Disable tool calling"),
    system: str | None = typer.Option(None, "--system", "-s", help="System prompt"),
    temperature: float = typer.Option(0.7, "--temperature", "-t"),
) -> None:
    """Ask a single question and print the answer (creates a throwaway session)."""
    _run_ask(prompt, provider, model, no_tools, system, temperature)


def _run_ask(prompt, provider, model, no_tools, system, temperature) -> None:
    async def _go() -> None:
        service = _service()
        try:
            session = await service.create_session(provider=provider, model=model, system_prompt=system)
            reply = await service.chat(
                ChatRequest(
                    message=prompt,
                    session_id=session.id,
                    provider=provider,
                    model=model,
                    system_prompt=system,
                    temperature=temperature,
                    use_tools=not no_tools,
                )
            )
            if reply.tool_calls:
                tools_used = ", ".join(sorted({c.name for c in reply.tool_calls}))
                console.print(f"[dim]tools: {tools_used} · steps: {reply.steps}[/dim]")
            console.print(Markdown(reply.content or "(no content)"))
            await service.delete_session(session.id)
        finally:
            await service.close()

    asyncio.run(_go())


# ── chat: interactive REPL ─────────────────────────────────────────
@app.command()
def chat(
    provider: str | None = typer.Option(None, "--provider", "-p"),
    model: str | None = typer.Option(None, "--model", "-m"),
    session_id: str | None = typer.Option(None, "--session", "-S", help="Resume a session"),
    system: str | None = typer.Option(None, "--system", "-s"),
    no_tools: bool = typer.Option(False, "--no-tools"),
) -> None:
    """Start an interactive chat session. Type /exit to quit, /clear to reset."""
    asyncio.run(_interactive(provider, model, session_id, system, no_tools))


async def _interactive(provider, model, session_id, system, no_tools) -> None:
    service = _service()
    session = None
    if session_id:
        session = await service.get_session(session_id)
    else:
        session = await service.create_session(provider=provider, model=model, system_prompt=system)

    console.print(
        Panel.fit(
            f"[bold]{service.settings.app_name}[/bold] · provider=[cyan]{session.provider}[/cyan] "
            f"· model=[cyan]{session.model}[/cyan]\n"
            "Type your message and press Enter. Commands: [bold]/clear[/bold], [bold]/exit[/bold]",
            title=f"session {session.id}",
            border_style="blue",
        )
    )
    try:
        while True:
            try:
                text = console.input("[bold green]you ›[/bold green] ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print()
                break
            if not text:
                continue
            if text in {"/exit", "/quit", ":q"}:
                break
            if text == "/clear":
                await service.clear_session(session.id)
                console.print("[dim]Conversation cleared.[/dim]")
                continue
            try:
                reply = await service.chat(
                    ChatRequest(
                        message=text,
                        session_id=session.id,
                        provider=provider,
                        model=model,
                        system_prompt=system,
                        use_tools=not no_tools,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                console.print(f"[red]error:[/red] {exc}")
                continue
            if reply.tool_calls:
                used = ", ".join(sorted({c.name for c in reply.tool_calls}))
                console.print(f"[dim]⚙ tools: {used} · steps: {reply.steps}[/dim]")
            console.print(Panel(Markdown(reply.content or "(no content)"), border_style="magenta", padding=(0, 1)))
    finally:
        console.print(f"[dim]session saved: {session.id}[/dim]")
        await service.close()


# ── serve: run API + web UI ────────────────────────────────────────
@app.command()
def serve(
    host: str | None = typer.Option(None, "--host"),
    port: int | None = typer.Option(None, "--port"),
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes (dev)"),
) -> None:
    """Start the HTTP API and web console."""
    import uvicorn

    settings = get_settings()
    target_host = host or settings.host
    target_port = port or settings.port
    console.print(f"[bold]AI Workspace[/bold] listening on [cyan]http://{target_host}:{target_port}[/cyan]")
    uvicorn.run(
        "ai_workspace.api.app:app",
        host=target_host,
        port=target_port,
        reload=reload,
        log_level=settings.log_level.lower(),
    )


# ── info commands ──────────────────────────────────────────────────
@app.command("providers")
def providers_cmd() -> None:
    """List providers and whether they are configured."""
    service = _service()
    table = Table(title="Providers", header_style="bold cyan")
    table.add_column("Name")
    table.add_column("Configured")
    table.add_column("Default model")
    table.add_column("Description")
    for p in service.providers():
        table.add_row(
            p.name,
            "[green]yes[/green]" if p.configured else "[red]no[/red]",
            p.default_model,
            p.description,
        )
    console.print(table)


@app.command("tools")
def tools_cmd() -> None:
    """List the built-in tools."""
    service = _service()
    table = Table(title="Tools", header_style="bold cyan")
    table.add_column("Name")
    table.add_column("Description")
    for t in service.tool_info():
        table.add_row(str(t["name"]), str(t["description"]))
    console.print(table)


@app.command("sessions")
def sessions_cmd(limit: int = typer.Option(20, "--limit", "-n")) -> None:
    """List recent chat sessions."""
    async def _go() -> None:
        service = _service()
        try:
            items = await service.list_sessions(limit=limit)
            table = Table(title="Sessions", header_style="bold cyan")
            table.add_column("ID")
            table.add_column("Title")
            table.add_column("Provider")
            table.add_column("Model")
            table.add_column("Updated")
            for s in items:
                table.add_row(
                    s.id,
                    s.title,
                    s.provider,
                    s.model,
                    s.updated_at.strftime("%Y-%m-%d %H:%M"),
                )
            console.print(table)
        finally:
            await service.close()

    asyncio.run(_go())


@app.command("config")
def config_cmd() -> None:
    """Show the effective configuration (secrets are masked)."""
    settings: Settings = get_settings()
    shown = {
        "app_name": settings.app_name,
        "version": __version__,
        "environment": settings.environment,
        "default_provider": settings.default_provider,
        "default_model": settings.default_model,
        "database_url": settings.database_url,
        "tools_enabled": settings.tools_enabled,
        "agent_max_steps": settings.agent_max_steps,
        "providers_configured": [
            name
            for name in ("openai", "anthropic", "groq", "ollama")
            if getattr(settings, f"{name}_api_key", None) or name == "ollama"
        ],
    }
    console.print_json(json.dumps(shown, ensure_ascii=False))


@app.command()
def version() -> None:
    """Print the application version."""
    console.print(f"ai-workspace {__version__}")


def main() -> None:  # entry point for `aiw`
    app()


if __name__ == "__main__":
    main()
