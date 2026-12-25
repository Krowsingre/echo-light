@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0Echo Light App"
set "PY=%~dp0.venv\Scripts\python.exe"
set "LOG=%~dp0test_results.log"
set "BASE=%~dp0_baseline_before_S5\Echo Light App"
set QT_QPA_PLATFORM=offscreen
rem Real-download test: fetches the tiny.en model (about 78 MB) once into this folder, then reuses it.
set "ECHO_TEST_MODEL_CACHE=%~dp0_test_model_cache"
set "PYTHONPATH=%cd%"
echo [tests] %date% %time% > "%LOG%"
"%PY%" --version >> "%LOG%" 2>&1
if exist "%BASE%\echo_ui\app.py" (
    echo. >> "%LOG%"
    echo ===== BEFORE: new tests against the UNFIXED baseline copy ^(failures expected^) ===== >> "%LOG%"
    set "ECHO_LIGHT_ROOT=%BASE%"
    "%PY%" -m pytest -v -p no:cacheprovider tests\test_high_fixes.py tests\test_strip_fixes.py >> "%LOG%" 2>&1
    echo [exit !errorlevel!] before-fix >> "%LOG%"
    set "ECHO_LIGHT_ROOT="
)
echo. >> "%LOG%"
echo ===== AFTER: full pytest suite against the current code ===== >> "%LOG%"
"%PY%" -m pytest -v -p no:cacheprovider -o python_files="test_*.py" tests >> "%LOG%" 2>&1
echo [exit !errorlevel!] pytest >> "%LOG%"
for %%F in (tests\*_validation.py) do (
    echo. >> "%LOG%"
    echo ===== script: %%F ===== >> "%LOG%"
    "%PY%" "%%F" >> "%LOG%" 2>&1
    echo [exit !errorlevel!] %%F >> "%LOG%"
)
echo. >> "%LOG%"
echo [tests] DONE >> "%LOG%"
