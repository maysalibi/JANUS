$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting JANUS Backend on http://127.0.0.1:8742 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "$Root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8742" `
    -WorkingDirectory "$Root\backend" `
    -PassThru

Write-Host "Starting JANUS Frontend dev server on http://localhost:5173 ..." -ForegroundColor Cyan
$frontend = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory "$Root\desktop\frontend" `
    -PassThru

Write-Host "JANUS services started. Press Enter to stop both servers." -ForegroundColor Green
[void][System.Console]::ReadLine()

Stop-Process -Id $frontend.Id -Force -ErrorAction SilentlyContinue
Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
