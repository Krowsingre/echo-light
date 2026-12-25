@echo off
setlocal
cd /d "%~dp0"
set LOG=%~dp0setup_venv.log
echo [setup] %date% %time% > "%LOG%"
echo [Echo Light] Building project environment in "%~dp0.venv" ...
if not exist ".venv\Scripts\python.exe" (
    echo [setup] creating venv >> "%LOG%"
    py -3 -m venv .venv >> "%LOG%" 2>&1
    if errorlevel 1 goto :fail
)
".venv\Scripts\python.exe" --version >> "%LOG%" 2>&1
".venv\Scripts\python.exe" -m pip install --upgrade pip >> "%LOG%" 2>&1
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -c "from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR; import faster_whisper, ctranslate2, av, numpy, psutil, pytest, pytestqt; print('PyQt6', PYQT_VERSION_STR, 'Qt', QT_VERSION_STR, '| faster-whisper', faster_whisper.__version__)" >> "%LOG%" 2>&1
if errorlevel 1 goto :fail
echo [setup] DONE OK >> "%LOG%"
echo [Echo Light] Done. Environment is ready.
exit /b 0
:fail
echo [setup] FAILED >> "%LOG%"
echo [Echo Light] Setup failed. See setup_venv.log
pause
exit /b 1
