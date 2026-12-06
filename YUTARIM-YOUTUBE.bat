@echo off
title YUTARIM - YouTube canli yayin
cd /d "%~dp0"
rem Oyun gorunmez bir Chrome'da calisir, goruntu ve muzik dogrudan YouTube'a gider. Pencere acmaya gerek yok.
rem Yayin anahtari: stream\key.txt (ilk calismada sorar). Kanal: MGP_CHANNEL (sohbet buradan okunur).
python -m pip install -q --disable-pip-version-check websocket-client chat-downloader
set MGP_GAME=yutarim
set MGP_TIKTOK=off
if "%MGP_CHANNEL%"=="" set MGP_CHANNEL=https://www.youtube.com/@nukieer/live
if "%MGP_HOST%"=="" set MGP_HOST=nukieer
:loop
git pull -q 2>nul
python stream\pc.py
echo Durdu, 10 saniye sonra yeniden basliyor...
timeout /t 10 >nul
goto loop
