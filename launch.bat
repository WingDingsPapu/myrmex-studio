@echo off
chcp 65001 >nul
title Myrmex Studio
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "URL=http://127.0.0.1:8787"
set "PY_BIN=python"
set "PYW_BIN=pythonw"
if exist "%ROOT%\.venv\Scripts\python.exe" set "PY_BIN=%ROOT%\.venv\Scripts\python.exe"
if exist "%ROOT%\.venv\Scripts\pythonw.exe" set "PYW_BIN=%ROOT%\.venv\Scripts\pythonw.exe"

"%PY_BIN%" -c "import json, urllib.request, sys; from pathlib import Path; v=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')).get('version',''); r=json.loads(urllib.request.urlopen('http://127.0.0.1:8787/api/system/version', timeout=1.0).read().decode()); sys.exit(0 if r.get('version')==v else 2)" "%ROOT%\VERSION.json" >nul 2>&1
if errorlevel 1 (
    powershell -NoProfile -Command "try { Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8787/api/system/shutdown -TimeoutSec 1 | Out-Null } catch {}; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*anthill_web*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
    timeout /t 1 /nobreak >nul
    cd /d "%ROOT%"
    where "%PYW_BIN%" >nul 2>&1
    if not errorlevel 1 (
        start "" "%PYW_BIN%" -m myrmex.ui.anthill_web
    ) else (
        start "" /b "%PY_BIN%" -m myrmex.ui.anthill_web
    )
    timeout /t 2 /nobreak >nul
)

set "APP_BROWSER="
if exist "%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe" set "APP_BROWSER=%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"
if not defined APP_BROWSER if exist "%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe" set "APP_BROWSER=%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"
if not defined APP_BROWSER if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "APP_BROWSER=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not defined APP_BROWSER if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "APP_BROWSER=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not defined APP_BROWSER if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "APP_BROWSER=%ProgramFiles%\Google\Chrome\Application\chrome.exe"

if defined APP_BROWSER (
    start "" "%APP_BROWSER%" --app="%URL%" --window-size=1380,860
) else (
    start "" "%URL%"
)
exit /b 0
