# Script khởi động Home Server
param (
    [switch]$Build = $false,
    [switch]$Named = $false
)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " [TravelWise Home Server] Khởi động hệ thống Windows 11   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Kiểm tra Docker
try {
    $dockerVer = docker version --format '{{.Server.Version}}' 2>$null
    if (-not $dockerVer) {
        Write-Host "[X] LỖI: Docker Desktop chưa chạy! Vui lòng khởi động Docker Desktop trước." -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Docker Engine đang hoạt động: v$dockerVer" -ForegroundColor Green
} catch {
    Write-Host "[X] LỖI: Không thể gọi lệnh docker. Hãy kiểm tra biến môi trường PATH." -ForegroundColor Red
    exit 1
}

# 2. Chuyển vào thư mục gốc của home-server
$PSScriptRootLocation = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeServerDir = Split-Path -Parent $PSScriptRootLocation
Set-Location $HomeServerDir

# 3. Chạy docker compose
$cmd = "docker compose up -d"
if ($Build) {
    $cmd += " --build"
}
if ($Named) {
    $cmd += " --profile named"
}

Write-Host "[>] Đang thực thi: $cmd ..." -ForegroundColor Yellow
Invoke-Expression $cmd

# 4. Chờ dịch vụ và hiển thị trạng thái
Start-Sleep -Seconds 3
Write-Host "`n[OK] Hệ thống đã khởi động thành công!" -ForegroundColor Green

# 5. Lấy URL trycloudflare nếu dùng Quick Tunnel
Write-Host "`n[>] Đang tìm kiếm URL Cloudflare Quick Tunnel..." -ForegroundColor Yellow
$timeout = 10
$found = $false
for ($i = 0; $i -lt $timeout; $i++) {
    $logs = docker logs homeserver-tunnel-quick 2>&1 | Out-String
    if ($logs -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com') {
        $url = $matches[0]
        Write-Host "==========================================================" -ForegroundColor Magenta
        Write-Host " PUBLIC HTTPS URL (Truy cập Internet toàn cầu):" -ForegroundColor White
        Write-Host " $url" -ForegroundColor Green
        Write-Host " -> Test API: $url/api" -ForegroundColor Cyan
        Write-Host " -> Health:   $url/health" -ForegroundColor Cyan
        Write-Host "==========================================================" -ForegroundColor Magenta
        $found = $true
        break
    }
    Start-Sleep -Seconds 1
}

if (-not $found) {
    Write-Host "[!] Đang thiết lập đường hầm, bạn có thể xem lại URL bất kỳ lúc nào bằng lệnh: .\scripts\status.ps1" -ForegroundColor Yellow
}
