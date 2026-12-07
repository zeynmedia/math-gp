@echo off
title MINECRAFT SUNUCU - Evora Pet Ciftligi
cd /d "%~dp0minecraft"
rem Paper 26.3 sunucusu. Java 25: Minecraft launcher'in kendi Java'si. Kapanirsa 5 sn sonra yeniden baslar.
rem the launcher names this folder "windows" (on Turkish Windows with a dotless i): take whatever is there
set "J="
for /d %%d in ("%APPDATA%\.minecraft\runtime\java-runtime-epsilon\*") do set "J=%%d\java-runtime-epsilon\bin\java.exe"
if not defined J set "J=java"
:loop
"%J%" -Xms2G -Xmx4G -XX:+UseG1GC -XX:+UseCompactObjectHeaders -XX:+DisableExplicitGC -jar paper.jar --nogui
timeout /t 5 >nul
goto loop
