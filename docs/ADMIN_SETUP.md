# HƯỚNG DẪN TẠO VÀ ĐĂNG NHẬP TÀI KHOẢN ADMIN (TRAVELWISE)

Tài liệu hướng dẫn tạo tài khoản Quản trị viên (`ADMIN`) cho môi trường phát triển và cách đăng nhập kiểm tra trên API Swagger UI hoặc Web Admin Dashboard.

---

## 1. Tạo tài khoản Admin bằng Seeder Script

Script `apps/api/scripts/seed_admin.py` khởi tạo tài khoản Admin mặc định cho môi trường development với đặc tính an toàn:
- Đọc mật khẩu từ biến môi trường `ADMIN_PASSWORD` (không hardcode mật khẩu trong source code).
- Không ghi đè mật khẩu nếu tài khoản đã tồn tại, chạy nhiều lần không tạo bản ghi trùng lặp (idempotent).
- Chặn chạy nếu `APP_ENV` / `ENVIRONMENT` là `production`.

### Thông tin tài khoản mặc định của Seeder
- **Full name:** `TravelWise Administrator`
- **Email:** `admin@travelwise.local`
- **Role:** `ADMIN`
- **Status:** Active (`is_active = True`)

### Câu lệnh chạy trên Windows PowerShell

```powershell
Set-Location "d:\TravelWise 1\TravelWise\apps\api"
$env:ADMIN_PASSWORD = "<MatKhauAdminManhCuaBan>"
.\.venv\Scripts\python.exe scripts\seed_admin.py
```

*(Hoặc dùng `uv run python scripts/seed_admin.py` nếu chạy qua `uv`.)*

Nếu muốn tạo tài khoản Admin với email khác hoặc nâng quyền một tài khoản `USER` sẵn có lên `ADMIN`, sử dụng CLI `scripts/create_admin.py`:

```powershell
Set-Location "d:\TravelWise 1\TravelWise\apps\api"
$env:ADMIN_PASSWORD = "<MatKhauMoi>"
.\.venv\Scripts\python.exe scripts\create_admin.py --email admin@travelwise.local --promote
```

---

## 2. Hướng dẫn khởi chạy và đăng nhập Admin

### Bước 1: Khởi chạy Backend API (`apps/api`)
```powershell
Set-Location "d:\TravelWise 1\TravelWise\apps\api"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### Bước 2: Đăng nhập qua Swagger UI hoặc HTTP Client
1. Mở `http://localhost:8000/docs`.
2. Chọn endpoint **`POST /api/v1/auth/login`**, nhấn **Try it out** và gửi:
   ```json
   {
     "email": "admin@travelwise.local",
     "password": "<MatKhauAdminBanDaCauHinh>"
   }
   ```
3. Sao chép `access_token` trong phản hồi, nhấn nút **Authorize** ở góc trên Swagger UI, dán token và xác nhận.
4. Gọi thử `GET /api/v1/auth/me` (kiểm tra `role: "ADMIN"`) và `GET /api/v1/users/` (trả về HTTP `200`).

### Bước 3: Đăng nhập trên Web Admin Dashboard (`apps/web`)
1. Khởi chạy Web Frontend:
   ```powershell
   Set-Location "d:\TravelWise 1\TravelWise\apps\web"
   npm run dev
   ```
2. Truy cập `http://localhost:3000/admin`.
3. Nhấn **Đăng nhập ADMIN**, nhập `admin@travelwise.local` và mật khẩu đã tạo ở Bước 1 để vào TravelWise Control Center.
4. *(Kiểm tra phân quyền)* Nếu đăng nhập bằng tài khoản `USER` thường trên `/admin`, giao diện sẽ chặn quyền truy cập (`403 — Không có quyền truy cập`) và các API quản trị Backend trả về `403 Forbidden`.
