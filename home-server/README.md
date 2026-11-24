# TravelWise Home Server (Windows 11 + Docker Compose + Cloudflare Tunnel)

Hệ thống hạ tầng Self-Hosted giúp biến máy tính cá nhân Windows 11 thành một cụm Backend Microservices phục vụ cho ứng dụng Mobile qua Internet toàn cầu mà **không cần IP tĩnh, không cần mở port Router, và hoàn toàn miễn phí**.

---

## 1. Kiến trúc hệ thống

```
CLIENT (Flutter Mobile / Browser 4G & Internet)
       │
       ▼ [HTTPS]
CLOUDFLARE EDGE NETWORK (trycloudflare.com / Named Domain)
       │
       ▼ [QUIC / HTTP2 Tunnel]
CLOUDFLARE TUNNEL (cloudflare/cloudflared container)
       │
       ▼ [Docker Internal Network]
CADDY REVERSE PROXY (:80)
       │
       ├─── /api/* ──────────► FASTAPI BACKEND (:8000)
       │                           │
       │                           ▼ (host.docker.internal:1433)
       │                       SQL SERVER (Chạy trên Windows Host)
       │
       └─── VOICE WORKER ────► TRAVELWISE VOICE AGENT (LiveKit Agent)
                                   │
                                   ▼ [WSS Outbound]
                               LIVEKIT CLOUD
```

---

## 2. Các dịch vụ trong hệ thống

| Container | Image / Source | Port nội bộ | Vai trò |
| :--- | :--- | :--- | :--- |
| **`homeserver-caddy`** | `caddy:2.9-alpine` | `8088 -> 80` | Reverse proxy, điều hướng request `/api/*`, kiểm tra sức khỏe `/health`. |
| **`homeserver-tunnel-quick`** | `cloudflare/cloudflared:latest` | Outbound | Mở kết nối ra Cloudflare Network, cấp domain HTTPS miễn phí. |
| **`travelwise-api`** | `apps/api` | `8000` | FastAPI backend, kết nối SQL Server máy chủ host qua `host.docker.internal`. |
| **`travelwise-voice-agent`** | `apps/voice-agent` | Outbound | AI Voice Assistant, kết nối LiveKit Cloud xử lý đàm thoại giọng nói. |

---

## 3. Hướng dẫn khởi động hệ thống Backend (Home Server)

### Cách 1: Click chuột 1 lần (Dễ nhất cho Windows)
- Vào thư mục `home-server`, click đúp chuột vào:
  👉 **`START_SERVER.bat`** (Hoặc ở thư mục gốc: `START_SERVER.bat`)
- Để lấy link Public Cloudflare bất kỳ lúc nào, click đúp vào:
  👉 **`GET_URL.bat`** *(Tự động in link và copy vào clipboard)*.

---

### Cách 2: Chạy bằng lệnh Terminal / PowerShell

Mở PowerShell tại thư mục `home-server`:
```powershell
cd E:\TravelWise\home-server

# 1. Khởi động tất cả container (chạy ngầm)
docker compose up -d

# (Nếu có thay đổi code ở apps/api hoặc apps/voice-agent, thêm --build):
# docker compose up -d --build

# 2. Lấy link Cloudflare Tunnel
.\scripts\get-url.ps1

# 3. Kiểm tra trạng thái hoạt động
docker compose ps

# 4. Tắt hệ thống khi nghỉ máy
docker compose down
```

---

## 4. Hướng dẫn chạy ứng dụng Flutter Mobile kết nối về Server

Sau khi lấy được link từ `GET_URL.bat` (ví dụ: `https://your-tunnel-name.trycloudflare.com`), bạn chạy ứng dụng Mobile như sau:

> [!IMPORTANT]
> Biến `TRAVELWISE_API_URL` **chỉ truyền domain gốc**, **tuyệt đối không thêm `/api` hay dấu `/` ở cuối**, vì trong code Flutter các API Service đã có sẵn prefix `/api/v1/...`.

### 1. Chạy trên trình duyệt Chrome (Giả lập màn hình điện thoại)
```powershell
cd E:\TravelWise\apps\mobile
flutter run -d chrome --dart-define=TRAVELWISE_API_URL=https://<your-tunnel-url>.trycloudflare.com
```

### 2. Chạy trên điện thoại thật (cắm cáp USB hoặc Wireless Debugging)
```powershell
cd E:\TravelWise\apps\mobile
flutter run --dart-define=TRAVELWISE_API_URL=https://<your-tunnel-url>.trycloudflare.com
```

### 3. Build file APK gửi cho máy khác cài đặt test 4G
```powershell
cd E:\TravelWise\apps\mobile
flutter build apk --dart-define=TRAVELWISE_API_URL=https://<your-tunnel-url>.trycloudflare.com
```
File APK sẽ được tạo tại:
`apps/mobile/build/app/outputs/flutter-apk/app-release.apk`

---

## 5. Các câu lệnh kiểm tra và xử lý sự cố (Troubleshooting)

### Kiểm tra sức khỏe toàn hệ thống (Healthcheck)
```powershell
cd E:\TravelWise\home-server
.\scripts\check-health.ps1
```
Script sẽ tự động ping kiểm tra:
1. Local Proxy Caddy (`http://127.0.0.1:8088/health`).
2. FastAPI Swagger Docs (`http://127.0.0.1:8088/api/docs`).
3. Cloudflare Tunnel Online Status.

### Xem log thời gian thực khi debug API hoặc Mobile
- **Log API:**
  ```powershell
  docker logs -f travelwise-api
  ```
- **Log Voice Agent:**
  ```powershell
  docker logs -f travelwise-voice-agent
  ```
- **Log Caddy Proxy:**
  ```powershell
  docker logs -f homeserver-caddy
  ```
- **Log Tunnel Cloudflare:**
  ```powershell
  docker logs -f homeserver-tunnel-quick
  ```
*(Bấm `Ctrl + C` để thoát màn hình xem log).*

---

## 6. Lưu ý về Database và Mạng Wifi

1. **SQL Server**:
   - Dịch vụ `MSSQL$SQLEXPRESS` phải đang chạy trên Windows host (Port `1433`).
   - Container `travelwise-api` kết nối trực tiếp đến database này qua cầu nối `host.docker.internal:1433`.
2. **Đổi Wifi máy tính**:
   - Cloudflare Tunnel tự động kết nối lại khi máy tính đổi sang Wifi khác hoặc dùng 4G mà không bị mất kết nối.
3. **Domain cố định vĩnh viễn (Named Tunnel)**:
   - Quick Tunnel (`trycloudflare.com`) sẽ đổi subdomain mỗi lần tắt/bật lại container.
   - Khi có domain riêng (mua rẻ ~25k VNĐ trên Namecheap/Porkbun), bạn chỉ cần điền `CLOUDFLARE_TUNNEL_TOKEN` vào file `.env` để chuyển sang Named Tunnel cố định vĩnh viễn không bao giờ đổi link.
