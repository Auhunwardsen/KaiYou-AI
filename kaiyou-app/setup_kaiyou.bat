@echo off
setlocal EnableExtensions DisableDelayedExpansion
title KaiYou setup
cd /d "%~dp0"
echo.
echo  ===============================================
echo    KaiYou - your free, private, offline AI  (setup)
echo  ===============================================
echo.
echo  No admin rights needed. Windows may only ask for permission when winget
echo  installs a program (Python, ffmpeg, Tesseract, Ollama) - you can say No to any of them.
echo.

REM ---------- 1. Python (works with the "py" launcher only, or python.exe on PATH) ----------
set "PY="
where py >nul 2>nul && py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && python --version >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [!] Python 3.10+ was not found.
  choice /C YN /M "Install Python 3.12 now with winget"
  if errorlevel 2 goto :nopython
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo Close this window and run setup_kaiyou.bat again so Python is on PATH.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [!] Your Python is older than 3.10. Install Python 3.12 from python.org or winget, then run this again.
  goto :nopython
)
for /f "delims=" %%v in ('%PY% --version 2^>^&1') do echo [ok] %%v  ^(%PY%^)
%PY% -c "import tkinter" >nul 2>nul
if errorlevel 1 echo [!] This Python has no tkinter - the KaiYou window needs it. Reinstall Python from python.org and keep "tcl/tk" ticked.

REM pip can be missing on some installs - bring it back quietly
%PY% -m pip --version >nul 2>nul
if errorlevel 1 %PY% -m ensurepip --upgrade >nul 2>nul

REM ---------- 2. Python packages ----------
echo.
echo Installing desktop libraries for indexing, artwork and MIDI comparison...
%PY% -m pip install --user --upgrade --disable-pip-version-check psutil numpy Pillow mido requests
%PY% -c "import tkinter, psutil, numpy, PIL.Image, mido, requests"
if errorlevel 1 (
  echo [!] Check the error above and repair the Python installation before opening the hub.
  pause
  exit /b 1
)
echo Installing optional Word and PDF readers...
for %%p in (pypdf python-docx) do (
  %PY% -m pip install --user --upgrade --quiet --disable-pip-version-check %%p >nul 2>nul
  if errorlevel 1 (echo [i] %%p skipped - KaiYou still works without it.) else (echo [ok] %%p)
)

REM ---------- 3. Optional tools (winget) ----------
echo.
set "HAVE_WINGET="
where winget >nul 2>nul && set "HAVE_WINGET=1"

REM ffmpeg: video/audio tools, /beat previews, Quick Editor, media learning
where ffmpeg >nul 2>nul && (echo [ok] ffmpeg found& goto :tesseract)
if not defined HAVE_WINGET (echo [i] ffmpeg not found and winget is missing - get it from https://www.gyan.dev/ffmpeg/builds/& goto :tesseract)
choice /C YN /M "Install ffmpeg (video/audio editing, Quick Editor, media learning) with winget"
if errorlevel 2 goto :tesseract
winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements

:tesseract
REM Tesseract OCR: reads text in images/screenshots for /absorb. winget id verified on winstall.app
REM (if it ever changes: winget search tesseract)
set "TESS_DIR="
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%ProgramFiles%\Tesseract-OCR"
if not defined TESS_DIR if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%LOCALAPPDATA%\Programs\Tesseract-OCR"
where tesseract >nul 2>nul && (echo [ok] Tesseract OCR found& goto :ollama)
if defined TESS_DIR goto :tesspath
if not defined HAVE_WINGET (echo [i] Tesseract not found and winget is missing - see https://github.com/UB-Mannheim/tesseract/wiki& goto :ollama)
choice /C YN /M "Install Tesseract OCR (lets KaiYou read text inside images) with winget"
if errorlevel 2 goto :ollama
winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%ProgramFiles%\Tesseract-OCR"
if not defined TESS_DIR if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%LOCALAPPDATA%\Programs\Tesseract-OCR"
if not defined TESS_DIR goto :ollama

:tesspath
REM Tesseract's installer doesn't add itself to PATH; KaiYou finds tools on PATH. Add it to YOUR user PATH only.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=$env:TESS_DIR; $p=[Environment]::GetEnvironmentVariable('Path','User'); if(-not $p){$p=''}; if(($p -split ';') -notcontains $d){ [Environment]::SetEnvironmentVariable('Path', (($p.TrimEnd(';') + ';' + $d).TrimStart(';')), 'User'); 'added' } else { 'present' }" > "%TEMP%\kaiyou_tess.txt" 2>nul
set "TESS_RES="
set /p TESS_RES=<"%TEMP%\kaiyou_tess.txt"
del "%TEMP%\kaiyou_tess.txt" >nul 2>nul
if /i "%TESS_RES%"=="added" (echo [ok] Tesseract added to your user PATH ^(takes effect in new windows^).) else (echo [ok] Tesseract: %TESS_DIR%)

REM ---------- 4. Ollama ----------
:ollama
echo.
set "OLLAMA="
for /f "delims=" %%i in ('where ollama 2^>nul') do if not defined OLLAMA set "OLLAMA=%%i"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not defined OLLAMA (
  echo [!] Ollama ^(the free local AI engine^) is not installed.
  choice /C YN /M "Install Ollama now with winget"
  if errorlevel 2 goto :noollama
  winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
)
if not defined OLLAMA goto :noollama
echo [ok] Ollama: %OLLAMA%

REM VRAM savers: flash attention + 8-bit KV cache roughly halve the memory the chat context uses.
echo.
echo Setting OLLAMA_FLASH_ATTENTION=1 and OLLAMA_KV_CACHE_TYPE=q8_0 (less VRAM, same quality)...
setx OLLAMA_FLASH_ATTENTION 1 >nul
setx OLLAMA_KV_CACHE_TYPE q8_0 >nul
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
echo [i] Quit Ollama from the tray once (or reboot) so it picks these up.

curl -s -o nul -m 2 http://127.0.0.1:11434/api/version
if errorlevel 1 (
  echo Starting Ollama...
  start "" /min "%OLLAMA%" serve
  timeout /t 5 /nobreak >nul
)

echo.
echo Downloading the AI models (one time, ~7 GB). This can take a while...
"%OLLAMA%" pull qwen3.5:9b
"%OLLAMA%" pull nomic-embed-text
choice /C YN /M "Also get the small 'lite' model (about 3 GB, for use while FL Studio is open)"
if not errorlevel 2 "%OLLAMA%" pull qwen3.5:4b
echo [i] In KaiYou type /model setup yes to size the model and context to your GPU (32K context on 10 GB cards).

REM ---------- 5. Shortcuts ----------
echo.
choice /C YN /M "Create a 'KaiYou' shortcut on your desktop"
if not errorlevel 2 (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\KaiYou.lnk');$s.TargetPath='%~dp0start_kaiyou.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;$i='%~dp0kaiyou\assets\kaiyou.ico';if(Test-Path $i){$s.IconLocation=$i}else{$s.IconLocation='%SystemRoot%\System32\shell32.dll,43'};$s.Description='KaiYou - private AI';$s.Save()"
  echo [ok] Desktop shortcut created.
)
choice /C YN /M "Start KaiYou automatically when you log in (you can undo with uninstall_kaiyou.bat)"
if not errorlevel 2 (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\KaiYou.lnk');$s.TargetPath='%~dp0start_kaiyou.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;$i='%~dp0kaiyou\assets\kaiyou.ico';if(Test-Path $i){$s.IconLocation=$i};$s.Save()"
  echo [ok] KaiYou will start at login.
)

echo.
echo  All set!  Double-click start_kaiyou.bat (or the desktop shortcut) to open KaiYou.
echo  New to it? Click the icons on the left, or type /help.
echo.
pause
exit /b 0

:nopython
echo Install Python from https://www.python.org/downloads/ (tick "Add to PATH"), then run this again.
pause
exit /b 1

:noollama
echo Install Ollama from https://ollama.com/download , then run this again.
pause
exit /b 1
