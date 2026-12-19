@echo off
setlocal EnableExtensions
cd /d "%~dp0"

REM ---------- make sure Ollama is running ----------
curl -s -o nul -m 2 http://127.0.0.1:11434/api/version
if not errorlevel 1 goto :kaiyou
if not defined OLLAMA_FLASH_ATTENTION set OLLAMA_FLASH_ATTENTION=1
if not defined OLLAMA_KV_CACHE_TYPE set OLLAMA_KV_CACHE_TYPE=q8_0
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" (
  start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
) else (
  powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'ollama' -ArgumentList 'serve' -WindowStyle Hidden" >nul 2>nul
)
REM give it up to ~10 s to come up (KaiYou also copes if it is still starting)
for /l %%i in (1,1,10) do (
  curl -s -o nul -m 1 http://127.0.0.1:11434/api/version && goto :kaiyou
  timeout /t 1 /nobreak >nul
)

:kaiyou
REM ---------- start the KaiYou desktop app without a console window ----------
where pyw >nul 2>nul && (start "" pyw -3 -m kaiyou.app & exit /b 0)
where pythonw >nul 2>nul && (start "" pythonw -m kaiyou.app & exit /b 0)
start "" /min python -m kaiyou.app
exit /b 0
