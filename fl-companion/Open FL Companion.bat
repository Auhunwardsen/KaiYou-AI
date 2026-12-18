@echo off
cd /d "%~dp0"
if exist "..\runtime\pythonw.exe" (
  start "" "..\runtime\pythonw.exe" -B -s "%~dp0companion.pyw"
  exit /b
)
start "" pyw "%~dp0companion.pyw" 2>nul || start "" pythonw "%~dp0companion.pyw"
