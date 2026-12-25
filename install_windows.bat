@echo off
setlocal
cd /d "%~dp0"

echo [Echo Light v0.0.1 Pass 1] Creating/updating local Python environment...
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 goto :fail
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto :fail
python -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo [Echo Light] Installation complete.
echo Run run_echo_light.bat to launch Echo Light.
pause
exit /b 0

:fail
echo.
echo [Echo Light] Installation failed.
pause
exit /b 1
