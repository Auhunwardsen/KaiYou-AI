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
echo  installs a program (Python, ffmpeg, Tesseract) - you can say No to any of them.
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
where tesseract >nul 2>nul && (echo [ok] Tesseract OCR found& goto :shortcuts)
if defined TESS_DIR goto :tesspath
if not defined HAVE_WINGET (echo [i] Tesseract not found and winget is missing - see https://github.com/UB-Mannheim/tesseract/wiki& goto :shortcuts)
choice /C YN /M "Install Tesseract OCR (lets KaiYou read text inside images) with winget"
if errorlevel 2 goto :shortcuts
winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%ProgramFiles%\Tesseract-OCR"
if not defined TESS_DIR if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "TESS_DIR=%LOCALAPPDATA%\Programs\Tesseract-OCR"
if not defined TESS_DIR goto :shortcuts

:tesspath
REM Tesseract's installer doesn't add itself to PATH; KaiYou finds tools on PATH. Add it to YOUR user PATH only.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=$env:TESS_DIR; $p=[Environment]::GetEnvironmentVariable('Path','User'); if(-not $p){$p=''}; if(($p -split ';') -notcontains $d){ [Environment]::SetEnvironmentVariable('Path', (($p.TrimEnd(';') + ';' + $d).TrimStart(';')), 'User'); 'added' } else { 'present' }" > "%TEMP%\kaiyou_tess.txt" 2>nul
set "TESS_RES="
set /p TESS_RES=<"%TEMP%\kaiyou_tess.txt"
del "%TEMP%\kaiyou_tess.txt" >nul 2>nul
if /i "%TESS_RES%"=="added" (echo [ok] Tesseract added to your user PATH ^(takes effect in new windows^).) else (echo [ok] Tesseract: %TESS_DIR%)

REM ---------- 4. Shortcuts ----------
:shortcuts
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
echo  For optional local AI, install Ollama from https://ollama.com/download and start it separately.
echo  In KaiYou, type /model setup to preview model downloads before deciding whether to proceed.
echo.
pause
exit /b 0

:nopython
echo Install Python from https://www.python.org/downloads/ (tick "Add to PATH"), then run this again.
pause
exit /b 1
