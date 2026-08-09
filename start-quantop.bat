@echo off
setlocal

set "QUANTOP_SECTOR_FUND_SCHEDULER_ENABLED=false"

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

timeout /t 2 /nobreak >nul

echo Starting quantop backend on http://127.0.0.1:8000
start "quantop-backend" cmd /k "cd /d D:\aicode\quantop\backend && python run.py"

echo Starting quantop frontend on http://127.0.0.1:3000
start "quantop-frontend" cmd /k "cd /d D:\aicode\quantop\frontend && npm run dev"

echo.
echo Open http://127.0.0.1:3000/video after both windows are ready.
echo.

endlocal
