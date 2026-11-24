# Script xem log
param (
    [string]$Service = ""
)

$PSScriptRootLocation = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeServerDir = Split-Path -Parent $PSScriptRootLocation
Set-Location $HomeServerDir

if ($Service) {
    Write-Host "[>] Đang xem log của service: $Service (Nhấn Ctrl+C để thoát)..." -ForegroundColor Yellow
    docker compose logs -f $Service
} else {
    Write-Host "[>] Đang xem log toàn hệ thống (Nhấn Ctrl+C để thoát)..." -ForegroundColor Yellow
    docker compose logs -f --tail 100
}
