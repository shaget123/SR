@echo off
cd /d "%~dp0"
echo =====================================================================
echo  Uruchamianie wezla pierscienia (Algorytm Tanenbauma + SunRPC)
echo =====================================================================

set "PY_CMD=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY_CMD=%~dp0.venv\Scripts\python.exe"
) else if exist "%~dp0program\.venv\Scripts\python.exe" (
    set "PY_CMD=%~dp0program\.venv\Scripts\python.exe"
)

"%PY_CMD%" "%~dp0program\main.py"

pause