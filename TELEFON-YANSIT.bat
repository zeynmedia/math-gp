@echo off
title TELEFON - ekran yansitma
rem Android telefonu PC ekranina yansitir (scrcpy). Telefonda USB hata ayiklama acik olmali.
rem Pencere kapanirsa (kablo cikti vb.) 3 saniye sonra yeniden dener.
set "D=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy_Microsoft.Winget.Source_8wekyb3d8bbwe\scrcpy-win64-v5.0.1"
:loop
"%D%\scrcpy.exe" --window-title "TELEFON" --stay-awake --max-fps 60 --video-bit-rate 8M
timeout /t 3 >nul
goto loop
