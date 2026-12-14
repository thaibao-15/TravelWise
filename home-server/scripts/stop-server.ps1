# Script dừng an toàn Home Server
Write-Host "[>] Đang dừng các container Home Server..." -ForegroundColor Yellow

$PSScriptRootLocation = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeServerDir = Split-Path -Parent $PSScriptRootLocation
Set-Location $HomeServerDir

docker compose stop

Write-Host "[OK] Đã dừng toàn bộ dịch vụ an toàn. Dữ liệu databases và cấu hình được bảo toàn nguyên vẹn." -ForegroundColor Green
