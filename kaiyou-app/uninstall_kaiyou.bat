@echo off
setlocal EnableExtensions
title Uninstall KaiYou
cd /d "%~dp0"
echo.
echo  Uninstall KaiYou / undo everything
echo  --------------------------------
echo.
set "PY=python"
where py >nul 2>nul && set "PY=py -3"

choice /C YN /M "1) Undo every PC change KaiYou made (from its change journal)"
if not errorlevel 2 (
  %PY% -c "from kaiyou import journal; print(journal.revert('all'))"
)

echo 2) Stopping KaiYou...
curl -s -m 5 -X POST -H "Content-Type: application/json" -d "{}" http://127.0.0.1:8765/api/shutdown >nul 2>nul

echo 3) Removing shortcuts...
powershell -NoProfile -Command "foreach($f in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Startup'))){ $p=Join-Path $f 'KaiYou.lnk'; if(Test-Path $p){Remove-Item $p; Write-Host ('   removed ' + $p)} }"

echo 4) Removing the Ollama settings setup added...
reg delete HKCU\Environment /v OLLAMA_FLASH_ATTENTION /f >nul 2>nul
reg delete HKCU\Environment /v OLLAMA_KV_CACHE_TYPE /f >nul 2>nul

echo.
choice /C YN /N /M "5) Delete ALL KaiYou data (memories, chats, notes in %USERPROFILE%\KaiYou)? [y/N] " /D N /T 30
if errorlevel 2 (
  echo    Kept your data in %USERPROFILE%\KaiYou
) else (
  rmdir /s /q "%USERPROFILE%\KaiYou" && echo    Deleted %USERPROFILE%\KaiYou
)

choice /C YN /N /M "6) Remove the AI models KaiYou downloaded (frees ~7 GB)? [y/N] " /D N /T 30
if not errorlevel 2 (
  ollama rm llama3.1:8b
  ollama rm llama3.2:3b
  for %%M in (qwen3.5-9b-agent qwen3.5:9b qwen3.5:4b) do ollama rm %%M
  ollama rm nomic-embed-text
)

echo.
echo Done. You can now delete this folder. (Ollama and Python stay installed - remove them in Windows Settings ^> Apps if you like.)
pause
