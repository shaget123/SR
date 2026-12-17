@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python --version >nul 2>&1
    if errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -B -c "import tkinter, sunrpc, psutil"
if errorlevel 1 goto failed
echo Instalacja zakonczona. Otworz uruchom.bat.
pause
exit /b 0

:failed
echo Sprawdz instalacje Pythona z Tkinterem i dostep do pakietow pip.
pause
exit /b 1
