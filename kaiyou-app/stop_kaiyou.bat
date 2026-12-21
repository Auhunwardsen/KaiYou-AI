@echo off
setlocal
cd /d "%~dp0"
echo Stopping KaiYou...
curl --fail --silent --max-time 5 -X POST -H "Content-Type: application/json" -d "{}" http://127.0.0.1:8765/api/shutdown >nul 2>nul
if errorlevel 1 (
  echo KaiYou did not accept the shutdown request.
  timeout /t 2 /nobreak >nul
  exit /b 1
)
echo KaiYou shutdown requested.
timeout /t 2 /nobreak >nul
exit /b 0
