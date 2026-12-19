@echo off
setlocal
cd /d "%~dp0.."
if exist "runtime\pythonw.exe" (
  set "PYTHONHOME="
  set "PYTHONPATH="
  set "PYTHONNOUSERSITE=1"
  start "" "runtime\pythonw.exe" -B dev\worker_monitor.py
  exit /b
)
if exist "..\test-runtime\python\pythonw.exe" (
  start "" "..\test-runtime\python\pythonw.exe" -B dev\worker_monitor.py
  exit /b
)
where pyw >nul 2>nul && (start "" pyw -3 -B dev\worker_monitor.py & exit /b)
where pythonw >nul 2>nul && (start "" pythonw -B dev\worker_monitor.py & exit /b)
echo Install Python 3.12 with Tcl/Tk, then reopen Worker Monitor.bat.
pause
