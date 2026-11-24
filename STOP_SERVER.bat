@echo off
title Tat TravelWise Home Server
echo ========================================================
echo  Dang dung toan bo he thong Home Server...
echo ========================================================
powershell -ExecutionPolicy Bypass -File "%~dp0home-server\scripts\stop-server.ps1"
echo.
echo He thong da dung hoan toan. Giai phong RAM va CPU thanh cong!
pause
