@echo off
REM CareGuard - one-command launcher (Windows). Double-click to start everything.
setlocal
cd /d "%~dp0backend"

if "%PORT%"=="" set PORT=8000

echo == CareGuard ==
echo Setting up Python environment...

if not exist ".venv" (
  python -m venv .venv
)
call .venv\Scripts\activate.bat

python -m pip install --quiet --upgrade pip >nul 2>&1
pip install --quiet -r requirements.txt

echo Starting CareGuard at http://localhost:%PORT%
start "" http://localhost:%PORT%
uvicorn app.main:app --host 0.0.0.0 --port %PORT%
endlocal
