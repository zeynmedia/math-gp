@echo off
title PROFIL PANELI
cd /d "%~dp0"
start "" chrome --app=http://127.0.0.1:8770 --window-size=1100,900
:loop
python stream\panel.py
echo Durdu, 5 saniye sonra yeniden...
timeout /t 5 >nul
goto loop
