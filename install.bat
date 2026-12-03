@echo off
chcp 65001 >nul
title Instalar Myrmex Studio
cd /d "%~dp0"
echo === Instalando Myrmex Studio ===
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip -q
.venv\Scripts\python.exe -m pip install -r requirements.txt -q
.venv\Scripts\python.exe -m pip install -e . --no-deps -q
.venv\Scripts\python.exe -m myrmex doctor
echo.
echo [LISTO] Ejecuta launch.bat para abrir Myrmex Studio.
pause
