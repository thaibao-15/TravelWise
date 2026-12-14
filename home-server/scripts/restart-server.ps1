# Script khởi động lại Home Server
$PSScriptRootLocation = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeServerDir = Split-Path -Parent $PSScriptRootLocation
Set-Location $HomeServerDir

Write-Host "[>] Đang khởi động lại hệ thống Home Server..." -ForegroundColor Yellow
docker compose restart

Start-Sleep -Seconds 2
& "$PSScriptRootLocation\status.ps1"
