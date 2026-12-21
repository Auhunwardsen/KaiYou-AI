@echo off
setlocal EnableExtensions
cd /d "%~dp0"

REM ---------- start the KaiYou desktop app without a console window ----------
where pyw >nul 2>nul && (start "" pyw -3 -m kaiyou.app & exit /b 0)
where pythonw >nul 2>nul && (start "" pythonw -m kaiyou.app & exit /b 0)
start "" /min python -m kaiyou.app
exit /b 0
