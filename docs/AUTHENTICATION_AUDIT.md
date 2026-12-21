# BÁO CÁO KIỂM TOÁN XÁC THỰC & PHÂN QUYỀN (AUTHENTICATION & RBAC AUDIT)

Tài liệu tổng hợp kết quả kiểm toán source code, gia cố bảo mật JWT & RBAC, tạo tài khoản Admin phát triển và kiểm thử thực tế trên nhánh `feature/web-admin-dashboard` của dự án **TravelWise**.

---

## 1. Hệ thống ban đầu đã có JWT chưa?

**Đã có JWT Access Token từ đầu, nhưng chưa hoàn chỉnh Refresh Token và Logout/thu hồi token.**

- **Cơ chế đã có sẵn trước khi bổ sung:**
  - Ký & giải mã JWT bằng `PyJWT` (`HS256`), cấu hình qua biến môi trường (`JWT_SECRET`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES=60`) tại `apps/api/app/core/config.py`.
  - Mật khẩu băm bằng `Bcrypt` thông qua `pwdlib` (`apps/api/app/core/security.py`).
  - Endpoint `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` trong `apps/api/app/api/routes/auth.py`.
  - Dependencies `get_current_user`, `get_current_user_optional`, `get_current_user_from_header_or_query`, `authenticate_websocket` trong `apps/api/app/api/deps.py`.
  - Next.js lưu `travelwise_token` trong `localStorage` và gửi header `Authorization: Bearer <token>` trong `apiFetch` (`apps/web/services/api.ts`, `apps/web/services/auth.service.ts`).
  - Flutter lưu token mã hóa bằng `FlutterSecureStorage` (`SecureStorageService`) và tự động gắn Bearer header / xóa token khi nhận `401` qua `DioClient` (`apps/mobile/lib/core/network/dio_client.dart`).
- **Thành phần thiếu đã được bổ sung trong đợt hoàn thiện này:**
  - **Refresh Token & Token Rotation (`POST /api/v1/auth/refresh`):** Phát hành thêm `refresh_token` (`type="refresh"`, `jti`, hạn `REFRESH_TOKEN_EXPIRE_MINUTES=10080` / 7 ngày) và xoay vòng (revoke `jti` cũ ngay khi làm mới).
  - **Logout & Thu hồi token (`POST /api/v1/auth/logout`):** Lưu `jti` bị thu hồi vào bảng `revoked_tokens` (`RevokedToken` model), đồng thời tích hợp thu hồi phía server khi đăng xuất trên Next.js `AuthService.logout()`.
  - **Hỗ trợ domain `.local` nội bộ (`admin@travelwise.local`):** Sửa lỗi `EmailStr` (`email-validator`) từ chối `.local` trả `422` bằng validator `AppEmail` giữ nguyên chuẩn kiểm tra cú pháp RFC.

---

## 2. Hệ thống ban đầu đã có phân quyền chưa?

- **Trên nhánh `main`:** Bảng `users` đã có cột `role` (`default="USER"`) và `is_active` (`default=True`), nhưng phân quyền RBAC chưa đầy đủ: `deps.py` chỉ có `get_current_user`, các endpoint quản trị (`GET /users/`, `POST /categories/`, `POST /places/`, `knowledge`, `images`, `is_active`) chưa chặn tài khoản `USER` thường.
- **Trên nhánh `feature/web-admin-dashboard`:**
  - Backend đã triển khai `UserRole`, `require_roles`, `require_admin` và siết phân quyền cho các endpoint quản trị + ownership (BOLA/IDOR) + chống SSRF proxy ảnh.
  - **Điểm thiếu mới phát hiện & đã khắc phục:** Giao diện Web Admin (`apps/web/components/admin/AdminShell.tsx`) trước đó chỉ hiển thị thanh cảnh báo khi user không phải `ADMIN` nhưng vẫn render toàn bộ màn hình `/admin/*`. Đã bổ sung cổng khóa truy cập UI (`Admin Access Gate`) chặn hoàn toàn người dùng chưa đăng nhập hoặc có vai trò `USER` (hiển thị màn hình `403 — Không có quyền truy cập`).
  - **Tài khoản Admin thực tế:** Cơ sở dữ liệu SQL Server cục bộ (`TravelWiseDB`) trước đó có 15 user nhưng **0 tài khoản ADMIN**. Đã tạo script `apps/api/scripts/seed_admin.py` và khởi tạo thành công tài khoản `admin@travelwise.local`.

---

## 3. Authentication Flow hiện tại

1. **Đăng ký (`POST /api/v1/auth/register`):** Nhận `email`, `password`, `full_name`; luôn gán cứng `role="USER"`, `is_active=True`; trả `409 Conflict` nếu trùng email.
2. **Đăng nhập (`POST /api/v1/auth/login`):** Kiểm tra `email`, đối chiếu `Bcrypt`, kiểm tra `is_active` (`403` nếu bị khóa), trả về `TokenResponse`:
   - `access_token` (`type="access"`, `jti`, `sub`, `email`, `role`, `exp` = 60 phút)
   - `refresh_token` (`type="refresh"`, `jti`, `sub`, `email`, `role`, `exp` = 7 ngày)
   - `token_type = "bearer"`, `expires_in = 3600`
3. **Truy cập API bảo vệ:** Client gửi `Authorization: Bearer <access_token>`. `_authenticate_token` giải mã JWT, từ chối nếu `type == "refresh"`, kiểm tra `jti` không nằm trong `revoked_tokens`, tải `User` từ SQL Server và xác minh `user.is_active == True`.
4. **Làm mới token (`POST /api/v1/auth/refresh`):** Xác thực chữ ký + `type == "refresh"` + chưa bị thu hồi + user active -> thu hồi `jti` cũ và cấp cặp token mới với `role` mới nhất từ DB.
5. **Đăng xuất (`POST /api/v1/auth/logout`):** Yêu cầu Access Token hợp lệ, ghi `jti` của `access_token` (và `refresh_token` nếu gửi kèm) vào `revoked_tokens`.

---

## 4. Các lỗ hổng đã phát hiện & xử lý

| Vấn đề phát hiện | Mức độ | Xử lý đã thực hiện |
|---|---|---|
| Chưa có Refresh Token & cơ chế thu hồi token khi Logout | Medium | Thêm `RevokedToken`, migration `d8f1a2b3c4e5`, `POST /auth/refresh` (rotation) và `POST /auth/logout` |
| `EmailStr` chặn domain `.local` (`admin@travelwise.local`) gây lỗi `422` khi login/getMe | Medium | Thêm `AppEmail` validator trong `app/schemas/auth.py` và `app/schemas/user.py` |
| `AdminShell.tsx` chỉ hiện banner cảnh báo, chưa khóa giao diện `/admin/*` với tài khoản `USER` | Medium | Thêm Admin Access Gate & màn hình chặn `403` trong `apps/web/components/admin/AdminShell.tsx` |
| DB phát triển cục bộ chưa có tài khoản `ADMIN` và chưa có seeder `admin@travelwise.local` | High (vận hành) | Tạo `apps/api/scripts/seed_admin.py` dùng biến môi trường `ADMIN_PASSWORD` và chạy kiểm chứng idempotent |

---

## 5. Các file đã thay đổi / bổ sung trong đợt kiểm toán này

- **Backend (`apps/api`):**
  - `apps/api/app/models/revoked_token.py` *(mới)* — Model `RevokedToken`
  - `apps/api/app/models/__init__.py` — Đăng ký `RevokedToken`
  - `apps/api/alembic/env.py` — Đăng ký `RevokedToken` cho Alembic
  - `apps/api/alembic/versions/d8f1a2b3c4e5_add_revoked_tokens_table.py` *(mới)* — Migration tạo bảng `revoked_tokens`
  - `apps/api/app/core/config.py` — Thêm `ENVIRONMENT`, `REFRESH_TOKEN_EXPIRE_MINUTES`
  - `apps/api/app/core/security.py` — Thêm `jti`, `type`, `create_refresh_token`, `decode_token`
  - `apps/api/app/schemas/auth.py` & `apps/api/app/schemas/user.py` — Thêm `AppEmail`, mở rộng `TokenResponse`, `RefreshTokenRequest`, `LogoutRequest`, `AuthMessageResponse`
  - `apps/api/app/services/auth_service.py` — Thêm kiểm tra/thu hồi `revoked_tokens`, `refresh_user_tokens`, `logout_user`
  - `apps/api/app/api/deps.py` — Từ chối refresh token dùng làm access token và kiểm tra `revoked_tokens`
  - `apps/api/app/api/routes/auth.py` — Thêm `POST /api/v1/auth/refresh` và `POST /api/v1/auth/logout`
  - `apps/api/scripts/seed_admin.py` *(mới)* — Script seed tài khoản `admin@travelwise.local`
  - `apps/api/tests/test_rbac_security.py` — Mở rộng bao phủ đủ `AUTH_01`–`AUTH_12`, Refresh Token & Logout
- **Frontend (`apps/web`):**
  - `apps/web/types/auth.ts` — Mở rộng `TokenResponse` tùy chọn `refresh_token`, `expires_in`
  - `apps/web/services/auth.service.ts` — Lưu `refresh_token` và gọi `/api/v1/auth/logout` khi đăng xuất
  - `apps/web/components/admin/AdminShell.tsx` — Khóa truy cập `/admin/*` nếu chưa đăng nhập hoặc `user.role !== "ADMIN"`

---

## 6. Database Migration đã thực hiện

- Database đang sử dụng: **Microsoft SQL Server (`TravelWiseDB`)** qua `pyodbc` (cấu hình trong `apps/api/.env`).
- Migration mới tạo: `apps/api/alembic/versions/d8f1a2b3c4e5_add_revoked_tokens_table.py` (tạo bảng `revoked_tokens` và index cho `jti`, `user_id`).
- Để tránh lỗi hoặc reset đối với database `TravelWiseDB` đã khởi tạo sẵn từ `TravelWiseDB.sql` (chưa stamp Alembic), `AuthService` tự động kiểm tra và tạo non-destructive riêng bảng `revoked_tokens` nếu chưa tồn tại (`SQLModel.metadata.create_all(..., tables=[revoked_table], checkfirst=True)`). Không xóa hay ghi đè bảng hoặc dữ liệu nào sẵn có.

---

## 7. Kết quả kiểm thử (PASS/FAIL)

### 7.1. Ma trận kiểm thử `AUTH_01` – `AUTH_12` (`apps/api/tests/test_rbac_security.py` + kiểm tra live SQL Server)

| Test ID | Nội dung kiểm thử | Kết quả |
|---|---|---|
| `AUTH_01` | Admin đăng nhập (`POST /api/v1/auth/login` với `admin@travelwise.local`) | **PASS** (HTTP `200`, nhận `access_token` + `refresh_token`) |
| `AUTH_02` | Đăng nhập sai mật khẩu | **PASS** (HTTP `401 Unauthorized`) |
| `AUTH_03` | Gọi `GET /api/v1/auth/me` với token Admin | **PASS** (HTTP `200`, đúng `email` & `role="ADMIN"`) |
| `AUTH_04` | Gọi Private API không có token | **PASS** (HTTP `401 Unauthorized`) |
| `AUTH_05` | Gọi API với Access Token / Refresh Token hết hạn | **PASS** (HTTP `401 Unauthorized`) |
| `AUTH_06` | Gọi API với Token sai chữ ký / không hợp lệ / token đã logout | **PASS** (HTTP `401 Unauthorized`) |
| `AUTH_07` | Admin truy cập Admin API (`/users/`, `/categories/`, `/places/`, `/knowledge`, `/images`) | **PASS** (HTTP `200` / `201`) |
| `AUTH_08` | User thường truy cập Admin API | **PASS** (HTTP `403 Forbidden`) |
| `AUTH_09` | User gửi `role="ADMIN"` khi đăng ký (`/auth/register`) hoặc cập nhật (`PATCH /users/{id}`) | **PASS** (`/register` ép `role="USER"`; `PATCH` trả `422`) |
| `AUTH_10` | User B truy cập / sửa Trip của User A (`/trips/{id}`, `/itinerary`, `/save-preview`, `/generate`) | **PASS** (HTTP `403 Forbidden`) |
| `AUTH_11` | User B truy cập / xóa Conversation của User A (`/conversations/{id}`, `/messages`) | **PASS** (HTTP `403 Forbidden`) |
| `AUTH_12` | Chạy `scripts/seed_admin.py` nhiều lần liên tiếp | **PASS** (Lần 1 `CREATED`, lần 2 `EXISTS (skipped)`, không trùng lặp, không ghi đè mật khẩu) |

### 7.2. Lệnh kiểm tra đã chạy sau chỉnh sửa cuối cùng

- `uvx pyright app/api app/schemas app/core app/services app/db scripts/seed_admin.py` → **`0 errors, 0 warnings, 0 informations`**.
- `.\.venv\Scripts\python.exe -m unittest tests\test_rbac_security.py` → **`Ran 8 tests in 10.907s — OK`**.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` → **`Ran 260 tests in 68.938s — OK (skipped=8)`**.
- Live smoke test với SQL Server `TravelWiseDB` (`login`, sai mật khẩu, `/auth/me`, `/users/`, `/refresh`, `/logout`, hậu logout `/auth/me` trả `401`) → **PASS**.
- Next.js `npm run build` trong `apps/web` → **Build thành công toàn bộ 25 route (kể cả `/admin/*`)**.

---

## 8. Các vấn đề / lưu ý còn tồn tại

1. **Public search / quiz routes:** `POST /api/v1/rag/search`, `POST /api/v1/rag/quiz/evaluate`, và `POST /api/v1/places/search-for-itinerary` đang mở không bắt buộc token để phục vụ luồng Voice Agent worker nội bộ và trải nghiệm thử; nếu triển khai production công khai, cân nhắc giới hạn rate-limit hoặc yêu cầu service token cho worker.
2. **Alembic stamp trên môi trường SQL Server hiện có:** Do database cục bộ được tạo trước từ `TravelWiseDB.sql`, nên nếu chạy Alembic migration chính thức trên server mới cần đối chiếu trạng thái `alembic stamp` trước khi `upgrade`.
3. **Biến môi trường `JWT_SECRET`:** Giá trị mặc định dự phòng trong code chỉ dùng cho dev/test; trên môi trường chạy thật bắt buộc cấu hình chuỗi bí mật mạnh trong `.env`.
