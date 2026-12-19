#!/usr/bin/env bash
# AI Workspace — one-command launcher (Linux / macOS)
# Creates a virtualenv if needed, installs the package, then starts the server.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3.11+ not found. Install it from https://www.python.org/downloads/"
  exit 1
fi

if [ ! -d .venv ]; then
  echo "→ Creating virtual environment (.venv)…"
  "$PY" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
if ! python -c "import ai_workspace" >/dev/null 2>&1; then
  echo "→ Installing AI Workspace (first run only)…"
  python -m pip install --upgrade pip >/dev/null
  pip install -e .
fi

PORT="${PORT:-8000}"
echo "→ Starting AI Workspace on http://localhost:${PORT}"
echo "  Web UI : http://localhost:${PORT}"
echo "  API doc: http://localhost:${PORT}/docs"
exec uvicorn ai_workspace.api.app:app --host 0.0.0.0 --port "${PORT}"
