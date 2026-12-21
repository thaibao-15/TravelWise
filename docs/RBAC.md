# PHÂN QUYỀN TRUY CẬP DỰA TRÊN VAI TRÒ (RBAC) — TRAVELWISE

Tài liệu mô tả mô hình vai trò (`USER`, `ADMIN`, `MANAGER`), cơ chế bảo vệ API và ma trận phân quyền thực tế trong `apps/api` và `apps/web`.

---

## 1. Vai trò (Roles) trong hệ thống

Định nghĩa trong `apps/api/app/models/user.py` (`User.role`) và `apps/api/app/api/deps.py` (`UserRole`):

- **`USER` (mặc định):** Người dùng thông thường. Mọi tài khoản tự đăng ký qua `POST /api/v1/auth/register` đều bắt buộc nhận vai trò `USER`.
- **`ADMIN`:** Quản trị viên hệ thống. Chỉ được tạo hoặc nâng cấp thông qua công cụ quản trị nội bộ (`apps/api/scripts/seed_admin.py` hoặc `apps/api/scripts/create_admin.py`).
- **`MANAGER`:** Vai trò chủ cơ sở / quản lý địa điểm được hỗ trợ cho nghiệp vụ phản hồi đánh giá (`POST /api/v1/reviews/{review_id}/reply`).

---

## 2. Cơ chế thực thi phân quyền (Enforcement)

### 2.1. Backend (`apps/api/app/api/deps.py`)
- `get_current_user`: Xác thực Access Token JWT (chữ ký, hạn `exp`, `type != "refresh"`, chưa bị thu hồi trong `revoked_tokens`), kiểm tra tài khoản tồn tại và `is_active == True` (`403` nếu bị khóa).
- `require_roles(*roles)`: Dependency kiểm tra `current_user.role` thuộc tập vai trò được phép; trả về **`403 Forbidden`** nếu không đủ quyền.
- `require_admin = require_roles(UserRole.ADMIN)`: Bảo vệ toàn bộ các endpoint quản trị.
- **Kiểm tra quyền sở hữu (Ownership / chống BOLA-IDOR):** Tại các tầng router và service (`trips.py`, `ItineraryPersistenceService`, `ConversationService`, `UserService`, `ReviewService`, `livekit.py`), tài nguyên cá nhân chỉ cho phép chủ sở hữu (`resource.user_id == current_user.id`) hoặc `ADMIN` thao tác.

### 2.2. Frontend Web Admin (`apps/web/components/admin/AdminShell.tsx`)
- Mọi trang dưới `/admin/**` được bọc bởi `AdminShell`.
- Khi chưa đăng nhập: khóa nội dung quản trị và yêu cầu đăng nhập tài khoản `ADMIN`.
- Khi đăng nhập bằng tài khoản `USER`: chặn render màn hình quản trị và hiển thị thông báo **`403 — Không có quyền truy cập`**.

---

## 3. Ma trận phân quyền theo chức năng

| Chức năng | USER | ADMIN | Ghi chú triển khai |
|---|---|---|---|
| Đăng ký / Đăng nhập / Refresh / Logout / `/auth/me` | Có | Có | `register` luôn gán `role="USER"` |
| Quản lý thông tin & hồ sơ cá nhân (`/users/me/profile`, `/users/{self}`) | Có | Có | `USER` không được sửa `is_active` hoặc `role` |
| Sử dụng AI Assistant (`/rag/ask`, `/rag/ask-stream`) | Có | Có | Kiểm tra sở hữu nếu gắn `conversation_id` |
| Sử dụng Voice Assistant (`/livekit/token`, `/stt/ws`, `/tts`, `/tts/stream`) | Có | Có | `USER` chỉ join room gắn hội thoại của mình; `ADMIN` được chỉ định `room_name` tùy chỉnh |
| Khám phá địa điểm, danh mục, đánh giá, thời tiết (Read) | Có | Có | Endpoint công khai (`GET`) |
| Viết / sửa / xóa đánh giá cá nhân & vote hữu ích (`/reviews/*`) | Có | Có | `USER` chỉ sửa/xóa bài của mình |
| Quản lý lịch trình cá nhân (`/trips/**`) | Có | Có | Kiểm tra quyền sở hữu trên mọi thao tác xem/tạo/sửa/xóa |
| Quản lý hội thoại cá nhân (`/conversations/**`) | Có | Có | Kiểm tra sở hữu; `USER` không được xóa hội thoại ẩn danh (`user_id=None`) |
| Quản lý địa điểm du lịch (`POST /api/v1/places/`) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` |
| Quản lý danh mục địa điểm (`POST /api/v1/categories/`) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` |
| Quản lý dữ liệu Knowledge Base (`POST /api/v1/places/{id}/knowledge`) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` |
| Quản lý hình ảnh địa điểm (`POST /api/v1/places/{id}/images`) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` |
| Phản hồi đánh giá từ quản trị (`POST /api/v1/reviews/{id}/reply`) | Không (`403`) | Có | Cho phép `ADMIN` hoặc `MANAGER` |
| Quản lý toàn bộ người dùng (`GET /users/`, `GET/PATCH/DELETE /users/{other_id}`, khóa tài khoản) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` / `UserService` |
| Kiểm tra kết nối LLM hệ thống (`POST /api/v1/rag/test-llm`) | Không (`403`) | Có | Bảo vệ bằng `Depends(require_admin)` |
| Giao diện thống kê & điều hành hệ thống (`/admin/**`) | Không (khóa `403` trên UI + API) | Có | Bảo vệ ở `AdminShell.tsx` và các API Backend |

---

## 4. Danh sách API được bảo vệ (trọng tâm RBAC & Ownership)

| Method | Endpoint | Yêu cầu xác thực / quyền |
|---|---|---|
| `GET` | `/api/v1/auth/me` | Authenticated (`USER` / `ADMIN`) |
| `POST` | `/api/v1/auth/logout` | Authenticated (`USER` / `ADMIN`) — thu hồi `jti` |
| `GET` | `/api/v1/users/` | **`ADMIN` only** (`require_admin`) |
| `GET` | `/api/v1/users/{user_id}` | Owner hoặc `ADMIN` |
| `PATCH` / `DELETE` | `/api/v1/users/{user_id}` | Owner hoặc `ADMIN` (`is_active` chỉ `ADMIN`) |
| `GET/POST/PUT` | `/api/v1/users/me/profile` | Authenticated (chính chủ) |
| `POST` | `/api/v1/categories/` | **`ADMIN` only** (`require_admin`) |
| `POST` | `/api/v1/places/` | **`ADMIN` only** (`require_admin`) |
| `POST` | `/api/v1/places/{place_id}/knowledge` | **`ADMIN` only** (`require_admin`) |
| `POST` | `/api/v1/places/{place_id}/images` | **`ADMIN` only** (`require_admin`) |
| `POST` | `/api/v1/reviews/{review_id}/reply` | `ADMIN` hoặc `MANAGER` |
| `POST` | `/api/v1/rag/test-llm` | **`ADMIN` only** (`require_admin`) |
| `POST` | `/api/v1/media/upload` | Authenticated (`USER` / `ADMIN`) |
| `GET/POST/PATCH/DELETE` | `/api/v1/trips/**`, `/api/v1/conversations/**` | Owner hoặc `ADMIN` (chặn BOLA/IDOR) |
| `POST` / `WS` / `GET` | `/api/v1/livekit/token`, `/api/v1/stt/ws`, `/api/v1/tts*` | Authenticated (`USER` / `ADMIN`) |
