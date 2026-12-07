@echo off
cd /d "%~dp0"
title TELEFON - ekran yansitma
rem Android cihazi PC ekranina yansitir (scrcpy). Cihazda USB hata ayiklama acik olmali.
rem Hangi cihaz: stream\device.txt (seri no). Pencere kapanirsa 3 saniye sonra yeniden dener.
set "D=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy_Microsoft.Winget.Source_8wekyb3d8bbwe\scrcpy-win64-v5.0.1"
set "SER="
if exist "stream\device.txt" set /p SER=<"stream\device.txt"
:loop
if defined SER ("%D%\scrcpy.exe" -s %SER% --window-title "TELEFON" --stay-awake --max-fps 60 --video-bit-rate 8M) else ("%D%\scrcpy.exe" --window-title "TELEFON" --stay-awake --max-fps 60 --video-bit-rate 8M)
timeout /t 3 >nul
goto loop
