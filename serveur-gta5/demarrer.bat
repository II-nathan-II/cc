@echo off
title Serveur GTA V (FiveM)
cd /d "%~dp0"

if not exist "artifacts\FXServer.exe" (
    echo Lance d'abord installer.ps1
    pause
    exit /b 1
)
if not exist "server-data\licence.cfg" (
    echo Mets ta cle de licence dans server-data\licence.cfg  ^(https://portal.cfx.re^)
    pause
    exit /b 1
)
findstr /c:"COLLE_TA_CLE_ICI" "server-data\licence.cfg" >nul && (
    echo Mets ta cle de licence dans server-data\licence.cfg  ^(https://portal.cfx.re^)
    pause
    exit /b 1
)

cd server-data
"..\artifacts\FXServer.exe" +exec server.cfg
pause
