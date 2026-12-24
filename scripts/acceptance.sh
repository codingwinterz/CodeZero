#!/usr/bin/env bash
# Checks a fresh clone of the committed code: install, build, eval, tests, then live API and proxy checks.
# Exits non-zero on the first failure. Needs git, bash, Python 3.11+, Node 20+ and internet for the installs.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
PIDS=()
FINISHED=0

cleanup() {
  local status=$?
  # Only reaching the last line counts as a pass. A killed or timed-out run must fail.
  [[ $FINISHED -eq 1 || $status -ne 0 ]] || status=1
  for pid in "${PIDS[@]:-}"; do [[ -n "$pid" ]] && kill "$pid" 2>/dev/null; done
  wait 2>/dev/null || true
  if [[ $status -eq 0 ]]; then
    rm -rf "$WORK" || true
    echo "ACCEPTANCE PASSED"
  else
    echo "ACCEPTANCE FAILED (exit $status). Logs: $WORK" >&2
  fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

step() { echo; echo "== $1"; }
# Run two commands at once and fail if either fails, showing its log.
both() {
  local a b ok=0
  "$1" > "$WORK/$1.log" 2>&1 & a=$!
  "$2" > "$WORK/$2.log" 2>&1 & b=$!
  wait "$a" || { ok=1; echo "$1 failed:" >&2; tail -40 "$WORK/$1.log" >&2; }
  wait "$b" || { ok=1; echo "$2 failed:" >&2; tail -40 "$WORK/$2.log" >&2; }
  return "$ok"
}

[[ -z "$(git -C "$SRC" status --porcelain)" ]] || echo "WARNING: uncommitted changes are not part of this check." >&2

step "Fresh clone"
git clone -q "$SRC" "$WORK/repo"
cd "$WORK/repo"
git log --oneline -1

PYTHON="${PYTHON:-}"
if [[ -z "$PYTHON" ]]; then
  for candidate in python3 python; do
    if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then PYTHON="$candidate"; break; fi
  done
fi
[[ -n "$PYTHON" ]] || { echo "Python 3.11+ not found." >&2; exit 1; }

install_backend() {
  if command -v uv >/dev/null; then
    uv venv -q --python "$PYTHON" backend/.venv || return 1
    uv pip install -q --python backend/.venv -r backend/requirements-dev.txt
    return
  fi
  "$PYTHON" -m venv backend/.venv || return 1
  local py=backend/.venv/bin/python
  [[ -x "$py" ]] || py=backend/.venv/Scripts/python.exe
  "$py" -m pip install -q --disable-pip-version-check -r backend/requirements-dev.txt
}
install_frontend() { (cd frontend && npm ci --no-audit --no-fund); }

step "Install"
both install_backend install_frontend
PY="$PWD/backend/.venv/bin/python"
[[ -x "$PY" ]] || PY="$PWD/backend/.venv/Scripts/python.exe"

step "Committed metrics match eval_results.json, then build"
node frontend/scripts/sync-metrics.mjs --check
(cd frontend && npm run build > "$WORK/build.log" 2>&1) || { tail -40 "$WORK/build.log" >&2; exit 1; }
[[ -f frontend/dist/index.html ]]

run_eval() { "$PY" backend/benchmarks/run_eval.py; }
run_tests() { (cd backend && "$PY" -m pytest -q); }
step "Eval and tests"
both run_eval run_tests
tail -1 "$WORK/run_tests.log"
"$PY" - <<'PY'
import json
s = json.load(open("backend/benchmarks/eval_results.json", encoding="utf-8"))["summary"]
c, t = s["rule_conformance"], s["triage_fidelity"]
assert c["conforming"] == c["critical_incidents"] > 0, c
assert len(c["strategies"]) == 4, c
assert t["under_triaged_count"] == 0, t
print(f"eval: rule-conformance {c['conforming']}/{c['critical_incidents']}, 0 under-triaged")
PY

step "Live checks"
read -r API WEB < <("$PY" -c '
import socket
s = [socket.socket() for _ in range(2)]
[x.bind(("127.0.0.1", 0)) for x in s]
print(*(x.getsockname()[1] for x in s))' | tr -d '\r')
(cd backend && exec "$PY" -m uvicorn app.main:app --port "$API") > "$WORK/backend.log" 2>&1 &
PIDS+=($!)
(cd frontend && CODEZERO_BACKEND="http://127.0.0.1:$API" exec node node_modules/vite/bin/vite.js preview --port "$WEB") > "$WORK/preview.log" 2>&1 &
PIDS+=($!)

"$PY" - "$API" "$WEB" <<'PY' || { for log in backend preview; do echo "-- $log"; tail -20 "$WORK/$log.log"; done >&2; exit 1; }
import asyncio, json, sys, time, urllib.error, urllib.request
import websockets

api, web = (f"http://127.0.0.1:{p}" for p in sys.argv[1:3])

def call(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()

for url in (f"{api}/api/health", f"{web}/"):
    for attempt in range(60):
        try:
            call(url)
            break
        except (urllib.error.URLError, ConnectionError):
            if attempt == 59:
                raise SystemExit(f"{url} did not start")
            time.sleep(0.5)

assert json.loads(call(f"{api}/api/state"))["incident_active"] is False, "a fresh start must have no incident"

EXPECTED = {
    "SCENARIO_1_NH48_TWO_WHEELER": ("NH48-HOSP-02", False),
    "SCENARIO_2_NH16_TRUCK_ENTRAPMENT": ("NH16-HOSP-02", True),
    "SCENARIO_3_HIGH_NOISE_FAILURE_FALLBACK": ("NH48-HOSP-02", False),
}
listed = json.loads(call(f"{api}/api/health"))["available_scenarios"]
assert set(listed) == set(EXPECTED), f"presets changed: {listed}"
for key, (hospital, rescue) in EXPECTED.items():
    s = json.loads(call(f"{api}/api/crash/scenario/{key}", "POST"))
    got = (s["selected_hospital"] or {}).get("hospital_id")
    assert got == hospital, f"{key}: expected {hospital}, got {got}"
    assert s["extrication_unit_dispatched"] is rescue, f"{key}: wrong rescue decision"
    edar = s["edar_police_report"]
    assert edar and edar["populated_field_count"] == 18, f"{key}: eDAR incomplete"
    empty = [k for k, v in edar.items() if v is None or v == ""]
    assert not empty, f"{key}: empty eDAR fields {empty}"
    assert s["decision_reasons"] and all(h["reasons"] and h["what_would_change"] for h in s["hospital_candidates"])
    print(f"{key}: {s['selected_hospital']['name']}, eDAR {edar['edar_case_id']}")

for page in ("/", "/bystander", "/er"):
    assert b'id="root"' in call(web + page), f"{page} not served"

async def through_the_proxy():
    async with websockets.connect(web.replace("http", "ws") + "/ws") as ws:
        first = json.loads(await asyncio.wait_for(ws.recv(), 10))
        iid = first["incident_id"]
        await asyncio.to_thread(call, f"{web}/api/incidents/{iid}/bay-lock", "POST", {"locked": True})
        for _ in range(5):
            if json.loads(await asyncio.wait_for(ws.recv(), 10)).get("bay_locked_at_ist"):
                return
        raise AssertionError("bay lock was not broadcast")

asyncio.run(through_the_proxy())
print("preview proxies /api and /ws, and a bay lock reaches connected screens")
PY

FINISHED=1
