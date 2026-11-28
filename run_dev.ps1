# =====================================================================
# TravelWise - One-Click Development Launcher for Windows PowerShell
# =====================================================================

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   TRAVELWISE - KHỞI CHẠY HỆ THỐNG TRÊN WINDOWS SHELL   " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Thư mục dự án: $projectRoot" -ForegroundColor Gray

# 1. Khởi chạy Core Backend (FastAPI - Port 8000)
Write-Host "`n[1/3] Đang mở Core Backend API (FastAPI)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectRoot\apps\api'; `$host.UI.RawUI.WindowTitle = 'TravelWise - Core Backend API (8000)'; Write-Host '=== TRAVELWISE FASTAPI SERVER (http://localhost:8000) ===' -ForegroundColor Cyan; uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

Start-Sleep -Seconds 2

# 2. Khởi chạy Realtime Voice Agent (LiveKit + Blaze AI)
Write-Host "[2/3] Đang mở Realtime Voice Agent..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectRoot\apps\voice-agent'; `$host.UI.RawUI.WindowTitle = 'TravelWise - Realtime Voice Agent'; Write-Host '=== TRAVELWISE VOICE AGENT (LiveKit + Blaze AI) ===' -ForegroundColor Green; uv run python main.py dev"

Start-Sleep -Seconds 2

# 3. Khởi chạy Flutter Mobile/Web Client (Chrome)
Write-Host "[3/3] Đang mở Flutter Client (Chrome)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:TEMP='D:\Temp'; `$env:TMP='D:\Temp'; cd '$projectRoot\apps\mobile'; `$host.UI.RawUI.WindowTitle = 'TravelWise - Flutter Web Client'; Write-Host '=== TRAVELWISE FLUTTER CLIENT ===' -ForegroundColor Yellow; flutter run -d chrome"

Write-Host "`nĐã kích hoạt cả 3 dịch vụ trên các cửa sổ PowerShell riêng biệt!" -ForegroundColor Green
Write-Host "- Backend API:   http://localhost:8000/docs" -ForegroundColor Gray
Write-Host "- Voice Agent:   Đang kết nối LiveKit Cloud & Blaze AI" -ForegroundColor Gray
Write-Host "- Flutter App:   Đang mở trình duyệt Chrome" -ForegroundColor Gray
Write-Host "==========================================================" -ForegroundColor Cyan
