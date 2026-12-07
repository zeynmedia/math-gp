@echo off
rem Minecraft mods klasorunu CIFTLIK / KOPRU (Fabric 26.3, Zoomify) icin ayarlar. Oyunu kapatip calistir, sonra TLauncher'da "Fabric 26.3" sec.
set "M=%APPDATA%\.minecraft"
del /q "%M%\mods\*.jar" 2>nul
copy /y "%M%\mods_fabric\*.jar" "%M%\mods\" >nul
echo Modlar CIFTLIK / KOPRU icin hazir. TLauncher'da "Fabric 26.3" sec.
pause
