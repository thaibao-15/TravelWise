# Hướng Dẫn Cấu Hình Cloudflare Tunnel

Home Server hỗ trợ 2 chế độ kết nối Cloudflare Tunnel:

---

## 1. Chế độ Quick Tunnel (Mặc định - Chưa có Domain)

- **Nguyên lý hoạt động**: Khi container `homeserver-tunnel-quick` khởi động, nó tự động bắt tay với mạng Anycast toàn cầu của Cloudflare mà không yêu cầu tài khoản hay tên miền.
- **Tên miền tạm thời**: Cloudflare cấp một subdomain ngẫu nhiên dạng:
  ```text
  https://xxxx-xxxx-xxxx-xxxx.trycloudflare.com
  ```
- **Cách lấy URL**:
  Mở terminal hoặc chạy script:
  ```powershell
  .\scripts\status.ps1
  # Hoặc xem trực tiếp:
  docker logs homeserver-tunnel-quick
  ```

---

## 2. Chế độ Named Tunnel (Khi bạn đã có Domain riêng)

Khi đã đăng ký domain (ví dụ: `mybrand.com` trên Cloudflare):

### Bước 1: Tạo Tunnel trên Cloudflare Zero Trust Dashboard
1. Truy cập [One.dash.cloudflare.com](https://one.dash.cloudflare.com/) > **Networks** > **Tunnels**.
2. Bấm **Create a tunnel** > Đặt tên (ví dụ: `windows-homeserver`).
3. Sao chép đoạn mã token (chuỗi ký tự dài sau `--token`).

### Bước 2: Cấu hình Public Hostnames
Tại tab **Public Hostnames** của Tunnel trên dashboard:
- **Subdomain**: `api` (hoặc `@` cho root domain)
- **Domain**: `mybrand.com`
- **Type**: `HTTP`
- **URL**: `caddy:80`

### Bước 3: Áp dụng vào Home Server
Mở file `.env` và điền token:
```env
CLOUDFLARE_TUNNEL_MODE=named
CLOUDFLARE_TUNNEL_TOKEN=eyJhIjoi...chuoi_token_cua_ban...
```

Sau đó dừng Quick Tunnel và khởi động Named Tunnel:
```powershell
docker compose stop tunnel-quick
docker compose --profile named up -d tunnel-named
```
Từ giờ bạn có thể truy cập backend qua: `https://api.mybrand.com/api/*` với SSL tự động của Cloudflare!
