@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Echo Light is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)
"%PY%" main_light.py --self-test
pause
