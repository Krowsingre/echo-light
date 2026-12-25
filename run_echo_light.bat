@echo off
setlocal
cd /d "%~dp0"
rem Use the app's own environment if installed (end-user install via install_windows.bat),
rem otherwise fall back to the project environment one folder up (development layout).
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Echo Light is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)
"%PY%" main_light.py
if errorlevel 1 pause
