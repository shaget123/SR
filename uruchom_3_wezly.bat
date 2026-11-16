@echo off
cd /d "%~dp0"
echo =====================================================================
echo  Uruchamianie 3 wezlow pierscienia w osobnych oknach
echo =====================================================================

set "PY_CMD=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY_CMD=%~dp0.venv\Scripts\python.exe"
) else if exist "%~dp0program\.venv\Scripts\python.exe" (
    set "PY_CMD=%~dp0program\.venv\Scripts\python.exe"
)

echo Uruchamianie Wezla 1 (Port: 5001, ID: 10)...
start "Wezel 1" "%PY_CMD%" "%~dp0program\main.py" 1
ping -n 2 127.0.0.1 >nul

echo Uruchamianie Wezla 2 (Port: 5002, ID: 20)...
start "Wezel 2" "%PY_CMD%" "%~dp0program\main.py" 2
ping -n 2 127.0.0.1 >nul

echo Uruchamianie Wezla 3 (Port: 5003, ID: 30)...
start "Wezel 3" "%PY_CMD%" "%~dp0program\main.py" 3

echo.
echo =====================================================================
echo  Wszystkie 3 okna zostaly otwarte!
echo  1. W kazdym oknie kliknij 'Uruchom Serwer Wezla'
echo  2. W dowolnym oknie kliknij 'Rozpocznij Wybory Lidera'
echo =====================================================================