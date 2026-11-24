# Script hiển thị trạng thái và thông tin URL của Home Server
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " [Trạng Thái Home Server Container] " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

docker compose ps

# Hiển thị URL Cloudflare Tunnel đang hoạt động
Write-Host "`n[>] Cloudflare Public URL:" -ForegroundColor Yellow
$logs = docker logs homeserver-tunnel-quick 2>&1 | Out-String
$matchedUrls = [regex]::Matches($logs, 'https://[-a-zA-Z0-9]+\.trycloudflare\.com')
if ($matchedUrls.Count -gt 0) {
    Write-Host "  URL: $($matchedUrls[$matchedUrls.Count - 1].Value)" -ForegroundColor Green
} else {
    Write-Host "  (Chưa tìm thấy hoặc đang dùng Named Tunnel)" -ForegroundColor Gray
}

Write-Host "  Local Proxy: http://127.0.0.1:8088" -ForegroundColor Cyan
