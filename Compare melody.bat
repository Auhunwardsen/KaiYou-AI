@echo off
setlocal
set "KAIYOU_PY=python"
where py >nul 2>nul && set "KAIYOU_PY=py -3"
set "FILE=%~f1"
cd /d "%~dp0"
if not defined FILE (
  echo Drag a MIDI export from the Piano roll onto Compare melody.bat.
  pause
  exit /b 1
)
if exist runtime\python.exe (
  runtime\python.exe -I -B kaiyou-app\dev\compare_melody.py "%FILE%"
) else (
  %KAIYOU_PY% -B kaiyou-app\dev\compare_melody.py "%FILE%"
)
pause
