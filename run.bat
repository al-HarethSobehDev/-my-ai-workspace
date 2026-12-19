@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title AI Workspace

REM ── Find Python ──────────────────────────────────────────────
set "PY="
where py >nul 2>nul && set "PY=py"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [ERROR] Python was not found.
  echo         Install Python 3.11+ from https://www.python.org/downloads/
  echo         ^(tick "Add python.exe to PATH" during install^)
  pause
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.11 or newer is required.
  %PY% --version
  echo         Download it from https://www.python.org/downloads/
  pause
  exit /b 1
)

REM ── Create virtual environment (first run) ───────────────────
if not exist ".venv\Scripts\python.exe" (
  echo - Creating virtual environment .venv ...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)

REM ── Install package (first run) ──────────────────────────────
".venv\Scripts\python.exe" -c "import ai_workspace" >nul 2>nul
if errorlevel 1 (
  echo - Installing AI Workspace ^(first run only, ~20s^) ...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\pip.exe" install -e .
  if errorlevel 1 (
    echo [ERROR] Installation failed. Check your internet connection.
    pause
    exit /b 1
  )
)

REM ── Start server ─────────────────────────────────────────────
set "PORT=8000"
if not "%~1"=="" set "PORT=%~1"

echo.
echo   Starting AI Workspace on http://localhost:%PORT%
echo     Web UI  : http://localhost:%PORT%
echo     API doc : http://localhost:%PORT%/docs
echo     Stop    : press Ctrl+C in this window
echo.

start "" "http://localhost:%PORT%"
".venv\Scripts\uvicorn.exe" ai_workspace.api.app:app --host 0.0.0.0 --port %PORT%
pause
