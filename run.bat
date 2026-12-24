@echo off
setlocal

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

if not exist "%ROOT_DIR%\backend\.venv\Scripts\uvicorn.exe" (
  echo [CodeZero] ERROR: backend\.venv\Scripts\uvicorn.exe not found.
  echo Run:
  echo   python -m venv backend\.venv
  echo   backend\.venv\Scripts\pip install -r backend\requirements.txt
  exit /b 1
)

if not exist "%ROOT_DIR%\frontend\node_modules" (
  echo [CodeZero] ERROR: frontend\node_modules not found.
  echo Run:
  echo   cd frontend ^&^& npm install
  exit /b 1
)

echo ============================================================================
echo   CodeZero - Live Emergency Command Console
echo   IIT Madras RSIC 2027 - Theme 03: Emergency Care That Saves Crash Victims
echo ============================================================================
echo [1/2] Starting FastAPI backend on http://localhost:8000 ...
start "CodeZero Backend (FastAPI)" cmd /k "cd /d "%ROOT_DIR%\backend" && .venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"

timeout /t 2 /nobreak >nul

echo [2/2] Starting Vite + React frontend on http://localhost:5173 ...
echo       Open http://localhost:5173 in Chrome or Edge for full SpeechRecognition.
start "CodeZero Frontend (Vite)" cmd /k "cd /d "%ROOT_DIR%\frontend" && npm run dev"

echo.
echo Both services launched in separate windows.
echo   - Backend API / Docs : http://localhost:8000/docs
echo   - Live WebSocket     : ws://localhost:8000/ws
echo   - Command Console    : http://localhost:5173
echo.
endlocal
