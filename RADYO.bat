@echo off
title RADYO - konusunca kisilir
cd /d "%~dp0"
rem Radyo (stream\radio.txt) hoparlorde calar; mikrofon (stream\mic.txt) konusunca muzigi kisar. Mikrofonun sesi calinmaz.
set /p R=<stream\radio.txt
set "M="
if exist stream\mic.txt set /p M=<stream\mic.txt
:loop
if not defined M goto plain
ffmpeg -hide_banner -loglevel error -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -i "%R%" -f dshow -audio_buffer_size 50 -i "audio=%M%" -filter_complex "[0:a]volume=0.35,aresample=44100,aformat=channel_layouts=stereo[m];[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=3[k];[m][k]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=700[a]" -map "[a]" -f wav - | ffplay -hide_banner -loglevel error -nodisp -autoexit -i -
goto again
:plain
ffmpeg -hide_banner -loglevel error -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -i "%R%" -af volume=0.35 -f wav - | ffplay -hide_banner -loglevel error -nodisp -autoexit -i -
:again
echo Radyo durdu, 3 saniye sonra yeniden...
timeout /t 3 >nul
goto loop
