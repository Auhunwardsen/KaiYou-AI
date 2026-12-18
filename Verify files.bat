@echo off
setlocal
set "KAIYOU_PY=python"
where py >nul 2>nul && set "KAIYOU_PY=py -3"
cd /d "%~dp0"
if exist runtime\python.exe (
  runtime\python.exe -I -B verify.py
) else (
  %KAIYOU_PY% -B verify.py
)
if errorlevel 1 echo Check QUICK START.txt for help.
pause
