@echo off
setlocal
cd /d "%~dp0"

echo [Echo Light] Creating/updating local Python environment...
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
echo [Echo Light] Downloading the Whisper Small speech model (about 480 MB, one time)...
python -m echo_ui.light_model
if errorlevel 1 goto :fail_model

echo.
echo [Echo Light] Installation complete.
echo Run run_echo_light.bat to launch Echo Light.
pause
exit /b 0

:fail_model
echo.
echo [Echo Light] The Python packages are installed, but the speech model could not be downloaded.
echo Check your internet connection, then run install_windows.bat again.
pause
exit /b 1

:fail
echo.
echo [Echo Light] Installation failed.
pause
exit /b 1
