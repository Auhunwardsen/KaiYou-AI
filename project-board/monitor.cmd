@echo off
setlocal
if /i "%~1"=="once" set "KAIYOU_ONCE=yes"
cd /d "%~dp0"
powershell.exe -NoProfile -Command "$last=''; do {try{$raw=Get-Content -Raw -LiteralPath 'progress.json' -ErrorAction Stop; if($raw -ne $last){$tasks=($raw|ConvertFrom-Json -ErrorAction Stop).tasks; if($last){Clear-Host}; Write-Host ('KAIYOU  /  PRODUCTION     '+@($tasks|Where-Object status -eq done).Count+' of '+$tasks.Count+' done     http://127.0.0.1:8766'); $tasks|Sort-Object @{Expression={@('running','blocked','queued','done').IndexOf($_.status)}}|Format-Table status,title,detail -Wrap -AutoSize; Write-Host 'Watching every 4 seconds. Press Ctrl+C to stop.'; $last=$raw}}catch{Write-Warning $_}; if($env:KAIYOU_ONCE -eq 'yes'){break}; Start-Sleep -Seconds 4}while($true)"

