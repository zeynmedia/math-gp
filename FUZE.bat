@echo off
title FUZE SAVASI SUNUCU - NeoForge 1.21.1 + Ballistix
cd /d "%~dp0minecraft-fuze"
rem NeoForge 1.21.1 sunucusu (Ballistix, Voltaic, Electrodynamics, Nuclear Science). Port 25566, RCON 25576.
set "J="
for /d %%d in ("%APPDATA%\.minecraft\runtime\java-runtime-epsilon\*") do set "J=%%d\java-runtime-epsilon\bin\java.exe"
if not defined J set "J=java"
:loop
"%J%" @user_jvm_args.txt @libraries/net/neoforged/neoforge/21.1.268/win_args.txt --nogui
timeout /t 5 >nul
goto loop
