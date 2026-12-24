#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]]; then
  UVICORN_BIN="$ROOT_DIR/backend/.venv/bin/uvicorn"
elif [[ -x "$ROOT_DIR/backend/venv/bin/uvicorn" ]]; then
  UVICORN_BIN="$ROOT_DIR/backend/venv/bin/uvicorn"
else
  echo "[CodeZero] ERROR: uvicorn not found in backend/.venv/bin or backend/venv/bin." >&2
  echo "Set up with:" >&2
  echo "  python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt" >&2
  exit 1
fi

if [[ ! -d "$ROOT_DIR/frontend/node_modules" ]]; then
  echo "[CodeZero] ERROR: frontend/node_modules not found." >&2
  echo "Run: (cd frontend && npm install)" >&2
  exit 1
fi

echo "============================================================================"
echo "  CodeZero - Live Emergency Command Console"
echo "  IIT Madras RSIC 2027 - Theme 03: Emergency Care That Saves Crash Victims"
echo "============================================================================"
echo "[1/2] Starting FastAPI backend on http://localhost:8000 ..."
(
  cd "$ROOT_DIR/backend"
  exec "$UVICORN_BIN" app.main:app --port 8000
) &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "[CodeZero] Stopping backend (PID $BACKEND_PID)..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 1.5

echo "[2/2] Starting Vite + React frontend..."
echo "      Open http://localhost:5173 in Chrome or Edge."
cd "$ROOT_DIR/frontend"
npm run dev
