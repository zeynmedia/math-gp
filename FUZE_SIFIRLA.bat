@echo off
title FUZE HARITA SIFIRLA
cd /d "%~dp0"
echo Fuze sunucusu kapatiliyor, Mattupolis sifirdan kuruluyor...
taskkill /fi "WINDOWTITLE eq FUZE SAVASI SUNUCU*" /t /f >nul 2>&1
timeout /t 3 >nul
python stream\fuze_sifirla.py
start "" "%~dp0FUZE.bat"
echo Bitti. Sunucu 1 dakika icinde acilir. Panel acik degilse PANEL.bat'i da calistir.
pause
