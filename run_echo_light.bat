@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Echo Light is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" main_light.py
if errorlevel 1 pause
