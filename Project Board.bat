@echo off
setlocal
set "KAIYOU_PY=python"
where py >nul 2>nul && set "KAIYOU_PY=py -3"
cd /d "%~dp0"
echo Open http://127.0.0.1:8766 in a browser. Press Ctrl+C to stop.
if exist "runtime\python.exe" (
  "runtime\python.exe" -I -B project-board\board.py serve
  if errorlevel 1 pause
  exit /b
)
if exist "..\test-runtime\python\python.exe" (
  "..\test-runtime\python\python.exe" -B project-board\board.py serve
) else (
  %KAIYOU_PY% project-board\board.py serve
)
if errorlevel 1 pause

