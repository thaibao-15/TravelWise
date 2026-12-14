@echo off
title TravelWise Home Server
echo ==========================================================
echo  DANG KHOI DONG HOME SERVER TREN WINDOWS 11...
echo ==========================================================
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File ".\scripts\start-server.ps1"
pause
