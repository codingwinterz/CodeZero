@echo off
setlocal

rem run.bat lan  (or set CODEZERO_HOST=0.0.0.0) lets phones on the same network connect.
if /i "%~1"=="lan" set "CODEZERO_HOST=0.0.0.0"
if not defined CODEZERO_HOST set "CODEZERO_HOST=127.0.0.1"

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

echo [1/2] Starting backend on port 8000 ...
start "CodeZero Backend (FastAPI)" /d "%ROOT_DIR%\backend" cmd /k .venv\Scripts\uvicorn.exe app.main:app --host %CODEZERO_HOST% --port 8000

set /a TRIES=0
:wait
curl -fs http://127.0.0.1:8000/api/health >nul 2>nul && goto ready
set /a TRIES+=1
if %TRIES% geq 20 (
  echo [CodeZero] ERROR: backend not healthy after 20 s. Check its window; port 8000 may be in use.
  exit /b 1
)
ping -n 2 127.0.0.1 >nul
goto wait

:ready
echo [2/2] Starting frontend on http://localhost:5173 ...
start "CodeZero Frontend (Vite)" /d "%ROOT_DIR%\frontend" cmd /k npm run dev

echo.
echo   Console    : http://localhost:5173
echo   Phone view : http://localhost:5173/bystander
echo   ER board   : http://localhost:5173/er
if "%CODEZERO_HOST%"=="0.0.0.0" echo   On a phone, replace localhost with this PC's Wi-Fi address (see ipconfig).
endlocal
