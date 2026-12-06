@echo off
title PROFIL - TikTok LIVE Studio penceresi
cd /d "%~dp0"
rem Profil inceleme ekrani. Oyuna gecmek icin OYUNA-GEC.bat, geri donmek icin PROFILE-GEC.bat (ayni pencere, yayin kesilmez).
python -m pip install -q --disable-pip-version-check websocket-client TikTokLive chat-downloader edge-tts
set MGP_MODE=window
set MGP_GAME=profil
set MGP_VOICE=0
:loop
git pull -q 2>nul
python stream\pc.py
echo Durdu, 10 saniye sonra yeniden basliyor...
timeout /t 10 >nul
goto loop
