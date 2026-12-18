@echo off
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\FL Companion Watcher.vbs" 2>nul
del "%USERPROFILE%\Desktop\FL Studio + Companion.lnk" 2>nul
del "%~dp0Launch FL + Companion.bat" 2>nul
taskkill /f /fi "WINDOWTITLE eq FL Companion" >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name like 'pythonw%%' or Name like 'pyw%%'\" | Where-Object { $_.CommandLine -like '*watcher.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo FL Companion auto-start removed. Your exports and notes in Documents\FL Companion are kept.
pause
