# AI Workspace

A production-ready, multi-provider **AI assistant platform** built with Python:

- 🤖 **Multi-provider chat** — OpenAI, Anthropic Claude, Groq, Ollama (local), and a built-in offline `mock` provider for demos/tests.
- 🧠 **Tool-calling agent** — iterative reason → act → observe loop with safe built-in tools (`calculator`, `current_time`, `web_search`, `list_files`, `read_file`, `write_file`).
- 💾 **Persistent memory** — sessions and messages stored in SQLite, or in memory for tests (`AIW_DATABASE_URL`).
- 🌐 **REST + SSE API** — FastAPI with OpenAPI docs, streaming tokens, structured error handling.
- 🖥️ **Web console** — polished dark/light UI served at `/` (multi-session sidebar, model switching, streaming, markdown rendering).
- ⌨️ **CLI** — `aiw ask`, `aiw chat`, `aiw serve`, `aiw providers`, `aiw tools`, `aiw sessions`.
- ✅ **Quality** — 42 unit/integration tests, ruff linting, Docker image, GitHub Actions CI.

---

## Quick start

```bash
# 1. Install (editable, with dev tools)
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 2. Run the server (API + web UI)
.venv/bin/uvicorn ai_workspace.api.app:app --host 0.0.0.0 --port 8000
#    or: .venv/bin/aiw serve --port 8000
```

Open **http://localhost:8000** for the web console, and **http://localhost:8000/docs** for the interactive API docs.

With the default `mock` provider you can immediately try:

| Input | What happens |
|---|---|
| `!calc (12 + 8) * 3` | Agent calls the `calculator` tool → `60` |
| `!time` | Agent calls the `current_time` tool |
| `!search FastAPI streaming` | Agent calls the `web_search` tool (offline demo) |
| `/echo hello` | Mock provider echoes `hello` |

---

## Configure a real provider

Copy `.env.example` to `.env` and set a key, e.g.:

```bash
AIW_DEFAULT_PROVIDER=openai
AIW_OPENAI_API_KEY=sk-...
AIW_OPENAI_MODEL=gpt-4o-mini
```

Supported providers (all selectable per request via `provider` / `model`):

| Provider | Env vars | Notes |
|---|---|---|
| `openai` | `AIW_OPENAI_API_KEY`, `AIW_OPENAI_BASE_URL`, `AIW_OPENAI_MODEL` | Any OpenAI-compatible endpoint (vLLM, LM Studio, …) |
| `anthropic` | `AIW_ANTHROPIC_API_KEY`, `AIW_ANTHROPIC_MODEL` | Claude Messages API (with tool use) |
| `groq` | `AIW_GROQ_API_KEY`, `AIW_GROQ_MODEL` | OpenAI-compatible |
| `ollama` | `AIW_OLLAMA_BASE_URL`, `AIW_OLLAMA_MODEL` | Local models, no key needed |
| `mock` | — | Offline deterministic provider |

---

## CLI usage

```bash
aiw version                 # print version
aiw ask "!calc 6 * 7"       # one-shot question
aiw ask "Explain SSE" -p openai -m gpt-4o-mini
aiw chat                    # interactive REPL (/clear, /exit)
aiw serve --port 8000       # start API + web UI
aiw providers               # list providers and configuration state
aiw tools                   # list built-in tools
aiw sessions                # list recent sessions
aiw config                  # show effective configuration
```

---

## API reference

Base URL: `/api/v1`

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service status, version, providers |
| `GET` | `/providers` | Providers with configuration state |
| `GET` | `/providers/catalog` | Providers + suggested models (used by the web UI) |
| `GET` | `/tools` | Built-in tools and JSON schemas |
| `POST` | `/sessions` | Create a session |
| `GET` | `/sessions?limit=&offset=` | List sessions |
| `GET` | `/sessions/{id}` | Session detail with messages |
| `PATCH` | `/sessions/{id}` | Update title / provider / model / system prompt |
| `DELETE` | `/sessions/{id}` | Delete a session |
| `POST` | `/sessions/{id}/clear` | Clear messages of a session |
| `POST` | `/chat` | Chat turn (with tool loop) |
| `POST` | `/chat/stream` | Chat turn, Server-Sent Events (`event: token`) |

### Example

```bash
curl -s -X POST http://localhost:8000/api/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"message": "!calc (12+8)*3", "provider": "mock"}'

# → {"session_id":"sess_...","provider":"mock","model":"mock-1",
#    "content":"60","steps":2,"tool_calls":[{"name":"calculator", ...}], ...}
```

Errors use a consistent envelope:

```json
{"error": {"code": "provider_not_configured", "message": "Provider 'openai' is not configured."}}
```

---

## Project layout

```
src/ai_workspace/
├── api/              # FastAPI app factory, routes, dependencies
├── core/             # Agent loop (tool calling) and ChatService orchestration
├── memory/           # ConversationStore: InMemoryStore + SQLiteStore
├── providers/        # LLMProvider contract + OpenAI/Groq, Anthropic, Ollama, Mock
├── tools/            # Tool framework + built-in tools (safe calculator, sandboxed FS)
├── web/              # Static web console (index.html, app.css, app.js)
├── cli.py            # Typer CLI (aiw)
├── config.py         # pydantic-settings configuration (AIW_* env vars)
├── errors.py         # Domain exception hierarchy
└── schemas.py        # Shared Pydantic models
tests/                # 42 pytest tests (tools, store, providers, agent, API, CLI)
```

### How the agent works

1. User message is appended to the session history.
2. The provider is asked for a response along with the tool schemas.
3. If the model requests tool calls, each tool runs (errors are returned as text instead of crashing) and the results are appended as `tool` messages.
4. Steps 2–3 repeat until the model answers without tool calls or `AIW_AGENT_MAX_STEPS` is reached.
5. The full trace (user → assistant tool-call → tool result → assistant answer) is persisted to the session.

---

## Development

```bash
make install-dev     # create venv + install with dev extras
make test            # pytest
make lint            # ruff check
make check           # lint + tests
make dev             # uvicorn with auto-reload
make clean
```

### Docker

```bash
docker compose up --build     # http://localhost:8000
# or
docker build -t ai-workspace . && docker run -p 8000:8000 -e AIW_OPENAI_API_KEY=sk-... ai-workspace
```

The image runs as a non-root user, ships a `HEALTHCHECK` on `/api/v1/health`, and stores data in the `/app/data` volume.

---

## Configuration reference

All settings use the `AIW_` prefix (see `.env.example` for the full list):

| Variable | Default | Description |
|---|---|---|
| `AIW_ENVIRONMENT` | `development` | Environment name |
| `AIW_LOG_LEVEL` | `INFO` | Logging level |
| `AIW_HOST` / `AIW_PORT` | `0.0.0.0` / `8000` | Bind address for `aiw serve` |
| `AIW_DATABASE_URL` | `sqlite+aiosqlite:///data/ai_workspace.db` | `memory://` or `sqlite:///<path>` |
| `AIW_DATA_DIR` | `./data` | Data + sandbox workspace folder |
| `AIW_DEFAULT_PROVIDER` | `mock` | Default provider |
| `AIW_DEFAULT_MODEL` | `mock-1` | Default model |
| `AIW_AGENT_MAX_STEPS` | `6` | Max tool loop iterations per turn |
| `AIW_TOOLS_ENABLED` | `true` | Enable tools and the file sandbox |
| `AIW_MAX_HISTORY_MESSAGES` | `40` | Context window trimming |

---

## Security notes

- The `calculator` tool evaluates arithmetic via a restricted AST walker — never `eval`.
- File tools (`list_files`, `read_file`, `write_file`) are sandboxed to `AIW_DATA_DIR/workspace` and reject path traversal.
- Provider keys live only in environment variables / `.env` (never in the repo).
- Error responses never leak internal tracebacks; stack traces go to logs only.

---

## License

Boost Software License 1.0 — see [LICENSE](LICENSE).
