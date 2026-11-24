# Script kiểm tra sức khỏe hệ thống (Healthcheck)
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " [Kiểm Tra Sức Khỏe Home Server - Healthcheck] " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Kiểm tra Caddy Reverse Proxy Local
Write-Host -NoNewline "[1/3] Kiểm tra Local Proxy (http://127.0.0.1:8088/health)... "
try {
    $resLocal = Invoke-RestMethod -Uri "http://127.0.0.1:8088/health" -TimeoutSec 3 -ErrorAction Stop
    Write-Host "[OK] $resLocal" -ForegroundColor Green
} catch {
    Write-Host "[FAILED] Không phản hồi: $($_.Exception.Message)" -ForegroundColor Red
}

# 2. Kiểm tra API nội bộ qua Proxy
Write-Host -NoNewline "[2/3] Kiểm tra API Service (http://127.0.0.1:8088/api/docs)... "
try {
    $resApi = Invoke-WebRequest -Uri "http://127.0.0.1:8088/api/docs" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    if ($resApi.StatusCode -eq 200) {
        Write-Host "[OK] FastAPI Online & Responsive" -ForegroundColor Green
    }
} catch {
    Write-Host "[FAILED] Không phản hồi: $($_.Exception.Message)" -ForegroundColor Red
}

# 3. Kiểm tra Cloudflare Public Tunnel
Write-Host -NoNewline "[3/3] Kiểm tra Cloudflare Tunnel... "
$logs = docker logs homeserver-tunnel-quick 2>&1 | Out-String
$matchedUrls = [regex]::Matches($logs, 'https://[-a-zA-Z0-9]+\.trycloudflare\.com')
if ($matchedUrls.Count -gt 0) {
    # Lấy URL mới nhất được cấp
    $tunnelUrl = $matchedUrls[$matchedUrls.Count - 1].Value
    Write-Host "[OK] Public URL: $tunnelUrl" -ForegroundColor Green
    try {
        $resTunnel = Invoke-RestMethod -Uri "$tunnelUrl/health" -TimeoutSec 5 -ErrorAction Stop
        Write-Host "       ↳ Ping test: OK ($resTunnel)" -ForegroundColor Cyan
    } catch {
        Write-Host "       ↳ Lưu ý DNS địa phương: Nếu mạng Viettel/VNPT chưa update DNS, dùng 1.1.1.1 hoặc truy cập bằng 4G di động." -ForegroundColor Yellow
    }
} else {
    Write-Host "[INFO] Chưa tìm thấy URL Quick Tunnel." -ForegroundColor Gray
}
