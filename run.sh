#!/usr/bin/env bash
set -euo pipefail

# ./run.sh lan  (or CODEZERO_HOST=0.0.0.0 ./run.sh) lets phones on the same network connect.
[[ "${1:-}" == "lan" ]] && CODEZERO_HOST="0.0.0.0"
export CODEZERO_HOST="${CODEZERO_HOST:-127.0.0.1}"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -x "$ROOT_DIR/backend/.venv/Scripts/uvicorn.exe" ]]; then
  UVICORN_BIN="$ROOT_DIR/backend/.venv/Scripts/uvicorn.exe"
elif [[ -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]]; then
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
  exec "$UVICORN_BIN" app.main:app --host "$CODEZERO_HOST" --port 8000
) &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "[CodeZero] Stopping backend (PID $BACKEND_PID)..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 40); do
  kill -0 "$BACKEND_PID" 2>/dev/null || { echo "[CodeZero] ERROR: backend stopped. Is port 8000 in use?" >&2; exit 1; }
  curl -fs http://127.0.0.1:8000/api/health >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fs http://127.0.0.1:8000/api/health >/dev/null || { echo "[CodeZero] ERROR: backend not healthy after 20 s." >&2; exit 1; }

echo "[2/2] Starting Vite + React frontend..."
echo "      Console http://localhost:5173 | phone /bystander | ER /er"
cd "$ROOT_DIR/frontend"
npm run dev
