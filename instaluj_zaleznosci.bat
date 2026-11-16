@echo off
cd /d "%~dp0"
echo =====================================================================
echo  Instalacja wymaganych bibliotek (SunRPC, termcolor)
echo =====================================================================
echo.
python -m pip install --upgrade pip
python -m pip install -r "%~dp0program\requirements.txt"
echo.
echo =====================================================================
echo  Gotowe! Mozesz teraz uruchomic program: uruchom.bat
echo =====================================================================
pause