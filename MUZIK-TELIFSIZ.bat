@echo off
title MUZIK - CC0 (telifsiz)
cd /d "%~dp0"
rem Kenney CC0 muzikleri: tamamen telifsiz, TikTok icin guvenli.
:loop
ffmpeg -hide_banner -loglevel error -re -f concat -safe 0 -i music.txt -af volume=0.30 -f wav - | ffplay -hide_banner -loglevel error -nodisp -autoexit -i -
timeout /t 2 >nul
goto loop
