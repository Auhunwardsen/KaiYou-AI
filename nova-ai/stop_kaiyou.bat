@echo off
setlocal
cd /d "%~dp0"
echo Stopping KaiYou...
curl -s -m 5 -X POST -H "Content-Type: application/json" -d "{}" http://127.0.0.1:8765/api/shutdown >nul 2>nul
REM free the GPU memory right away (handy before an FL Studio session)
where ollama >nul 2>nul && (
  ollama stop llama3.1:8b >nul 2>nul
  ollama stop llama3.2:3b >nul 2>nul
)
echo Done. Models unloaded, VRAM freed.
timeout /t 2 /nobreak >nul
