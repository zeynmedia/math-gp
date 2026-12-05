@echo off
title Math GP - TikTok LIVE Studio penceresi
cd /d "%~dp0"
rem Oyun 9:16 bir Chrome penceresinde acilir; TikTok LIVE Studio bu pencereyi ve sistem sesini yayinlar.
rem Spiker anahtari ve TikTok kullanici adi: stream\ses-anahtari.ps1
python -m pip install -q --disable-pip-version-check websocket-client TikTokLive chat-downloader edge-tts && python -m pip install -q -U --disable-pip-version-check edge-tts
set MGP_MODE=window
:loop
git pull -q 2>nul
python stream\pc.py
echo Durdu, 10 saniye sonra yeniden basliyor...
timeout /t 10 >nul
goto loop
