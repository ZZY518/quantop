@echo off
setlocal

rem Scheduled jobs and external pushes are opt-in; run backend with --scheduler when needed.
set "QUANTOP_SCHEDULER_ENABLED=false"

echo Checking port 8000...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /r /c:":8000 .*LISTENING"') do (
    echo Closing process %%a on port 8000
    taskkill /F /PID %%a >nul 2>&1
)

echo Checking port 3000...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /r /c:":3000 .*LISTENING"') do (
    echo Closing process %%a on port 3000
    taskkill /F /PID %%a >nul 2>&1
)

echo Checking quantop worker...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter 'Name=''python.exe''' | Where-Object { $_.CommandLine -match 'run_worker\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

timeout /t 2 /nobreak >nul

echo Starting quantop backend on http://127.0.0.1:8000
start "quantop-backend" /D "%~dp0backend" cmd /k "..\.venv\Scripts\python.exe run.py"

echo Starting quantop frontend on http://127.0.0.1:3000
start "quantop-frontend" /D "%~dp0frontend" cmd /k "npm run dev"

echo Starting quantop worker...
start "quantop-worker" /D "%~dp0scripts" cmd /k "..\.venv\Scripts\python.exe run_worker.py"

echo.
echo Open http://127.0.0.1:3000/video after all windows are ready.
echo.

endlocal
