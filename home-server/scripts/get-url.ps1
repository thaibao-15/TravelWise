# Hiển thị nhanh URL Cloudflare Quick Tunnel đang hoạt động
$ErrorActionPreference = 'SilentlyContinue'

# Cách 1: Lấy từ docker logs
$logs = (docker logs homeserver-tunnel-quick 2>&1) | Out-String

# Cách 2: Nếu chưa có thì thử với tên container khác hoặc docker compose logs
if (-not ($logs -match 'https://[-a-zA-Z0-9]+\.trycloudflare\.com')) {
    $logs = (docker compose -f "$PSScriptRoot\..\docker-compose.yml" logs tunnel-quick 2>&1) | Out-String
}

$matchedUrls = [regex]::Matches($logs, 'https://[-a-zA-Z0-9]+\.trycloudflare\.com')

if ($matchedUrls.Count -gt 0) {
    $url = $matchedUrls[$matchedUrls.Count - 1].Value
    Write-Host "`n========================================================" -ForegroundColor Cyan
    Write-Host " [CLOUDFLARE PUBLIC URL]" -ForegroundColor Yellow
    Write-Host " $url" -ForegroundColor Green
    Write-Host "--------------------------------------------------------" -ForegroundColor Gray
    Write-Host " Swagger Docs : $url/api/docs" -ForegroundColor White
    Write-Host " Flutter URL  : $url/api" -ForegroundColor White
    Write-Host "========================================================`n" -ForegroundColor Cyan
    
    try {
        Set-Clipboard -Value $url
        Write-Host "(Da tu dong copy link vao Clipboard, chi can Ctrl+V de dan!)`n" -ForegroundColor Gray
    } catch {
        # Bo qua neu console khong ho tro clipboard
    }
} else {
    Write-Host "`n[!] Chua tim thay link Quick Tunnel." -ForegroundColor Red
    Write-Host "Dang kiem tra trang thai container:" -ForegroundColor Yellow
    docker ps --filter "name=homeserver-tunnel" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    Write-Host "`nNeu container chua bat, ban hay chay: .\scripts\start-server.ps1`n" -ForegroundColor Gray
}
