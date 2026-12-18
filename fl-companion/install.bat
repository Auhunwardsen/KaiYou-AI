@echo off
setlocal EnableDelayedExpansion
title FL Companion setup
cd /d "%~dp0"
echo.
echo  ===== FL Companion setup =====
echo.

rem ---- find Python (py launcher first, then python on PATH)
set "PYW="
for /f "delims=" %%P in ('where pyw 2^>nul') do if not defined PYW set "PYW=%%P"
if not defined PYW for /f "delims=" %%P in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%P"
if not defined PYW (
  echo  Python was not found. Install Python 3.10+ from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during install. Then run this again.
  pause & exit /b 1
)
echo  Python: !PYW!
echo  No extra packages needed - FL Companion only uses what comes with Python.
echo.

rem ---- find FL Studio
set "FLEXE="
for /d %%D in ("%ProgramFiles%\Image-Line\FL Studio*") do if exist "%%D\FL64.exe" set "FLEXE=%%D\FL64.exe"
if defined FLEXE (echo  FL Studio: !FLEXE!) else (echo  FL Studio not found in Program Files - the auto-detect option still works.)
echo.
echo  How should FL Companion open?
echo    [1] Automatically whenever FL Studio starts  (tiny background watcher, ~10 MB RAM)  - recommended
echo    [2] Only from a desktop shortcut "FL Studio + Companion"  (zero background use)
echo    [3] Both
choice /c 123 /n /m "  Pick 1, 2 or 3: "
set MODE=%errorlevel%

set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
if %MODE% neq 2 (
  > "%STARTUP%\FL Companion Watcher.vbs" echo CreateObject("WScript.Shell").Run """!PYW!"" ""%~dp0watcher.pyw""", 0, False
  start "" "!PYW!" "%~dp0watcher.pyw"
  echo  + Watcher installed and running. It starts with Windows.
)
if %MODE% neq 1 (
  > "%~dp0Launch FL + Companion.bat" (
    echo @echo off
    if defined FLEXE (echo start "" "!FLEXE!") else (echo echo Open FL Studio yourself - path not found.)
    echo start "" "!PYW!" "%~dp0companion.pyw"
  )
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\FL Studio + Companion.lnk');$s.TargetPath='%~dp0Launch FL + Companion.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;$i='%~dp0assets\flcompanion.ico';if(Test-Path $i){$s.IconLocation=$i}elseif('!FLEXE!'){$s.IconLocation='!FLEXE!,0'};$s.Save()"
  echo  + Desktop shortcut "FL Studio + Companion" created.
)
echo.
echo  Tip: in FL Studio go to Options ^> File settings ^> Browser extra search folders and add
echo       %USERPROFILE%\Documents\FL Companion\Exports
echo       so everything you make shows up in FL's Browser for drag and drop.
echo.
echo  Done. Open it any time with: "!PYW!" "%~dp0companion.pyw"
pause
