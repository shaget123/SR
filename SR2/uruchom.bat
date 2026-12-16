@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Najpierw uruchom instaluj_zaleznosci.bat w rozpakowanym folderze.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B "program\main.py"
if errorlevel 1 (
    echo Sprawdz konfiguracje i instalacje bibliotek.
    pause
    exit /b 1
)
