@echo off
title Math GP - RTX 3060 yayin makinesi
cd /d "%~dp0"

rem ---- first run: install what is missing (Python, Chrome, ffmpeg, Python packages) ----
where python >nul 2>&1 || winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
where ffmpeg >nul 2>&1 || winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
if not exist "C:\Program Files\Google\Chrome\Application\chrome.exe" winget install -e --id Google.Chrome --accept-source-agreements --accept-package-agreements
python -m pip install -q --disable-pip-version-check chat-downloader websocket-client TikTokLive && python -m pip install -q -U --disable-pip-version-check edge-tts

rem ---- start with Windows: a shortcut to this file in the Startup folder ----
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Math GP.lnk"
if not exist "%LNK%" powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%');$s.TargetPath='%~f0';$s.WorkingDirectory='%~dp0';$s.Save()"

rem ---- never sleep (the screen may turn off, the stream keeps going) ----
powercfg /change standby-timeout-ac 0 >nul 2>&1
powercfg /change hibernate-timeout-ac 0 >nul 2>&1

rem MGP_DISPLAY: which display to stream (0 = first). It must be portrait 1080x1920 (rotated monitor or virtual display).
set MGP_MODE=gpu
rem TikTok LIVE Studio captures the screen + system sound: play the stream audio on the speakers too
set MGP_SPEAKERS=1
if "%MGP_DISPLAY%"=="" set MGP_DISPLAY=0

:loop
git pull -q 2>nul
python stream\pc.py
echo Yayin durdu, 10 saniye sonra yeniden basliyor...
timeout /t 10 >nul
goto loop
