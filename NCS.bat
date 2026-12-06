@echo off
title NCS MUZIK
cd /d "%~dp0"
rem NCS telifsiz muzik (YouTube). Yayin aciklamasina yaz: Music: NCS (NoCopyrightSounds)
:loop
python stream\ncs.py 22
timeout /t 3 >nul
goto loop
