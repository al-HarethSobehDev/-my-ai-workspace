@echo off
REM AI Workspace - one-command launcher (Windows)
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set PY=py) else (set PY=python)
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.11+ not found. Install it from https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist .venv (
  echo - Creating virtual environment .venv ...
  %PY% -m venv .venv
)
call .venv\Scripts\activate.bat

.venv\Scripts\python -c "import ai_workspace" >nul 2>nul
if errorlevel 1 (
  echo - Installing AI Workspace ^(first run only^) ...
  .venv\Scripts\python -m pip install --upgrade pip >nul
  .venv\Scripts\pip install -e .
)

set PORT=8000
if not "%1"=="" set PORT=%1
echo - Starting AI Workspace on http://localhost:%PORT%
echo   Web UI : http://localhost:%PORT%
echo   API doc: http://localhost:%PORT%/docs
.venv\Scripts\uvicorn ai_workspace.api.app:app --host 0.0.0.0 --port %PORT%
pause
