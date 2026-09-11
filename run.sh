#!/usr/bin/env bash
# CareGuard — one-command launcher (macOS / Linux).
# Creates a venv, installs deps, seeds in-memory state, serves API + UI, opens browser.
set -e
cd "$(dirname "$0")/backend"

PORT="${PORT:-8000}"
echo "== CareGuard =="
echo "Setting up Python environment..."

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --quiet --upgrade pip >/dev/null 2>&1 || true
pip install --quiet -r requirements.txt

URL="http://localhost:${PORT}"
echo "Starting CareGuard at ${URL}"
# open the browser shortly after the server comes up
( sleep 2; (command -v xdg-open >/dev/null && xdg-open "$URL") \
        || (command -v open >/dev/null && open "$URL") ) >/dev/null 2>&1 &

exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
