@echo off
setlocal
cd /d "%~dp0nova-ai"
set "module=nova.profiles"
set "options="
if /i "%~1"=="live" set "module=nova.live_center"
if /i "%~1"=="monitor" (
  set "module=nova.live_center"
  set "options=--monitor"
)
if exist "..\runtime\pythonw.exe" (
  set "PYTHONHOME="
  set "PYTHONPATH="
  set "PYTHONNOUSERSITE=1"
  set "PYTHONDONTWRITEBYTECODE=1"
  start "" "..\runtime\pythonw.exe" -B -m %module% %options%
  exit /b
)
if exist "..\..\test-runtime\python\pythonw.exe" (
  start "" "..\..\test-runtime\python\pythonw.exe" -B -m %module% %options%
  exit /b
)
where pyw >nul 2>nul && (start "" pyw -3 -m %module% %options% & exit /b)
where pythonw >nul 2>nul && (start "" pythonw -m %module% %options% & exit /b)
echo Install Python 3.12 with Tcl/Tk using nova-ai\setup_kaiyou.bat, then reopen this launcher.
pause

