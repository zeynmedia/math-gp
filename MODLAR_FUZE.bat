@echo off
rem Minecraft mods klasorunu FUZE SAVASI (NeoForge 1.21.1) icin ayarlar. Oyunu kapatip calistir, sonra TLauncher'da "NeoForge 1.21.1" sec.
set "M=%APPDATA%\.minecraft"
del /q "%M%\mods\*.jar" 2>nul
copy /y "%M%\mods_neoforge\*.jar" "%M%\mods\" >nul
echo Modlar FUZE SAVASI icin hazir. TLauncher'da "NeoForge 1.21.1" sec.
pause
