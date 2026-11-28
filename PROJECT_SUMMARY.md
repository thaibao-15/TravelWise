# 🌟 BÁO CÁO TỔNG QUAN HỆ THỐNG TRAVELWISE

> **TravelWise** là nền tảng hỗ trợ du lịch thông minh toàn trình đa nền tảng (**AI-Powered Travel Platform**), tích hợp công nghệ **Trí tuệ nhân tạo tạo sinh (GenAI RAG)** và **Trợ lý đàm thoại giọng nói hai chiều thời gian thực (LiveKit WebRTC + Blaze AI)** với avatar 3D tương tác nhép môi sống động.

---

## 📑 MỤC LỤC
1. [Giới Thiệu Tổng Quan](#1-giới-thiệu-tổng-quan)
2. [Kiến Trúc Hệ Thống (Architecture)](#2-kiến-trúc-hệ-thống-architecture)
3. [Chi Tiết Các Phân Hệ Cốt Lõi](#3-chi-tiết-các-phân-hệ-cốt-lõi)
   - [3.1. Backend API (`apps/api`)](#31-backend-api-appsapi)
   - [3.2. Realtime Voice Agent (`apps/voice-agent`)](#32-realtime-voice-agent-appsvoice-agent)
   - [3.3. Web Frontend (`apps/web`)](#33-web-frontend-appsweb)
   - [3.4. Mobile App (`apps/mobile`)](#34-mobile-app-appsmobile)
4. [Các Tính Năng & Điểm Nổi Bật](#4-các-tính-năng--điểm-nổi-bật)
5. [Luồng Dữ Liệu Thời Gian Thực (Sequence Flow)](#5-luồng-dữ-liệu-thời-gian-thực-sequence-flow)
6. [Hướng Dẫn Cài Đặt & Khởi Chạy](#6-hướng-dẫn-cài-đặt--khởi-chạy)

---

## 1. GIỚI THIỆU TỔNG QUAN

TravelWise giải quyết các khó khăn phổ biến của du khách:
- Mất nhiều thời gian tìm kiếm thông tin phân tán, thiếu tin cậy về địa điểm ăn uống, vui chơi.
- Khó khăn trong việc lên lịch trình tối ưu đường đi, thời gian và sở thích cá nhân.
- Cần một "hướng dẫn viên bản địa ảo" có thể trò chuyện tự nhiên bằng giọng nói hai chiều, hỗ trợ giải đáp tức thì mọi lúc mọi nơi ngay trong chuyến đi.

---

## 2. KIẾN TRÚC HỆ THỐNG (ARCHITECTURE)

Dự án được xây dựng theo mô hình **Monorepo** hiện đại, tách biệt rõ ràng giữa tầng Core API, Realtime Agent Worker, Giao diện Web và Mobile.

```mermaid
graph TD
    subgraph Clients["📱 Tầng Ứng Dụng Người Dùng (Clients)"]
        Mobile["📱 Mobile App (Flutter)<br/>Avatar 3D nhép môi & Bản đồ"]
        Web["🌐 Web Portal (Next.js 16)<br/>Giao diện Web & Voice Test"]
    end

    subgraph RealtimeCloud["☁️ Hạ Tầng Thời Gian Thực"]
        LiveKitCloud["LiveKit WebRTC Cloud<br/>Truyền tải Audio song công hai chiều"]
    end

    subgraph VoiceWorker["🎙️ Realtime Voice Agent (apps/voice-agent)"]
        STT["Blaze AI STT<br/>Nhận diện giọng nói Việt"]
        VAD["Silero VAD + Adaptive Endpointing<br/>Phát hiện giọng nói & Ngắt lời"]
        TTS["Blaze AI TTS<br/>Tổng hợp giọng đọc bản địa tự nhiên"]
        Coordinator["Turn Coordinator<br/>Quản lý lượt đàm thoại & Đo độ trễ"]
    end

    subgraph CoreBackend["🚀 Core Backend (apps/api)"]
        FastAPI["FastAPI REST & Streaming Server"]
        RAGChain["RAG Pipeline (LangChain)"]
        LLM["Google Gemini 2.5 Flash"]
        ChromaStore["Chroma Vector Database<br/>(Dữ liệu tri thức du lịch)"]
        SQLServer["Microsoft SQL Server<br/>(Users, Itineraries, Bookings)"]
    end

    Mobile <-->|WebRTC Opus Audio| LiveKitCloud
    Web <-->|WebRTC Opus Audio| LiveKitCloud
    LiveKitCloud <-->|WebRTC Audio Frames| VoiceWorker
    
    VoiceWorker -->|HTTP Stream RAG Ask| FastAPI
    Mobile -->|REST API & Auth| FastAPI
    Web -->|REST API & Auth| FastAPI

    FastAPI --> SQLServer
    FastAPI --> ChromaStore
    FastAPI --> LLM
```

---

## 3. CHI TIẾT CÁC PHÂN HỆ CỐT LÕI

### 3.1. Backend API (`apps/api`)
- **Ngôn ngữ & Framework:** Python 3.14 / 3.12, FastAPI, SQLModel (Pydantic + SQLAlchemy).
- **Cơ sở dữ liệu:**
  - **Microsoft SQL Server:** Lưu trữ người dùng, quyền hạn, lịch sử chuyến đi, địa điểm yêu thích, đánh giá.
  - **ChromaDB:** Cơ sở dữ liệu Vector lưu trữ dữ liệu nhúng (embeddings) về hàng nghìn danh lam thắng cảnh, quán ăn, ẩm thực bản địa đã được thu thập và tiền xử lý.
- **RAG & GenAI Engine:**
  - Tích hợp **LangChain** và **Google Gemini 2.5 Flash**.
  - Pipeline RAG với cơ chế lọc thông minh, giới hạn số lần truy vấn ChromaDB ở chế độ Voice để tối ưu thời gian phản hồi.
  - Cơ chế Streaming token qua Server-Sent Events (SSE) và HTTP streaming chunked.
- **Bảo mật & Tích hợp:** Xác thực JWT (JSON Web Token), cấp phát LiveKit Room Token có chữ ký số.

---

### 3.2. Realtime Voice Agent (`apps/voice-agent`)
Worker độc lập chạy ngầm kết nối trực tiếp đến LiveKit Cloud qua WebRTC:
- **Nhận diện giọng nói (STT):** Tích hợp **Blaze AI STT Realtime WebSocket** chuyên sâu tiếng Việt, độ chính xác cao ngay cả với phương ngữ vùng miền.
- **Tổng hợp giọng nói (TTS):** Tích hợp **Blaze AI TTS Realtime WebSocket** với các giọng đọc truyền cảm bản địa (Đà Nẵng, Hà Nội, Sài Gòn), tốc độ đàm thoại tự nhiên chuẩn `1.0`.
- **Hỗ trợ ngắt lời tức thì (Full Barge-in Interruption):** Nhờ tích hợp **Silero VAD** và thuật toán `Adaptive Endpoint Delay`, ngay khi người dùng cất giọng ngắt lời, Agent sẽ lập tức dừng phát audio trong vòng vài mili-giây.
- **Pipelined Audio Streamer:** Stream câu trả lời của Gemini đến đâu sẽ đẩy sang TTS tổng hợp âm thanh đến đó, giúp thời gian phản hồi âm thanh đầu tiên (**TTFA**) chỉ còn **~0.7s - 1.2s**.
- **Bộ lọc âm thoại (`clean_for_tts`):** Tự động lọc sạch cú pháp Markdown (`**`, `-`, `#`), URL, Emojis để giọng đọc tự nhiên, không bị vấp từ máy móc.
- **Persona sinh động:** Tự xưng danh tính nhất quán ("Linh AI" hoặc "Nam AI") theo giọng đọc mà người dùng chọn.

---

### 3.3. Web Frontend (`apps/web`)
- **Công nghệ:** Next.js 16 (App Router), React, TypeScript, Tailwind CSS, Bun runtime.
- **Chức năng:**
  - Cổng thông tin khám phá du lịch, tìm kiếm điểm đến, bài viết cẩm nang.
  - Trình lập lịch trình trực quan với giao diện Canvas và bản đồ.
  - Phòng thử nghiệm tương tác giọng nói LiveKit (`/voice-guide`, `/livekit-test`).

---

### 3.4. Mobile App (`apps/mobile`)
- **Công nghệ:** Flutter SDK, Dart, State Management với Riverpod.
- **Chức năng:**
  - Trợ lý ảo AI đàm thoại thời gian thực tích hợp mô hình **Avatar 3D**.
  - **Khẩu hình nhép môi thời gian thực (Realtime Lip-sync):** Avatar tự động nhép môi và chớp mắt biểu cảm đồng bộ theo từng khung âm thanh phát ra từ Blaze TTS.
  - Bản đồ du lịch tích hợp định vị GPS, chỉ đường và gợi ý địa điểm xung quanh.
  - Quản lý chuyến đi offline/online, xem chi tiết lịch trình theo từng ngày.

---

## 4. CÁC TÍNH NĂNG & ĐIỂM NỔI BẬT

| Tính Năng | Mô Tả Chi Tiết |
| :--- | :--- |
| 🗣️ **Đàm thoại tự nhiên hai chiều** | Nói chuyện tự nhiên như người bạn bản địa ("mình - bạn", đệm từ *"nè"*, *"nhen"*, *"chill cực kỳ"*). |
| ⚡ **Độ trễ phản hồi siêu thấp** | Xử lý song song LLM Token Stream + TTS Audio Stream, đạt độ trễ dưới 1 giây. |
| 🛑 **Ngắt lời linh hoạt (Barge-in)** | Du khách có thể nói chen ngang bất cứ lúc nào, AI ngắt giọng lập tức để lắng nghe. |
| 🗺️ **Tự động thiết kế lịch trình** | Chỉ cần ra lệnh giọng nói: *"Lên cho mình lịch trình Đà Nẵng 3 ngày 2 đêm"*, AI sẽ thiết kế toàn bộ lịch trình hợp lý nhất. |
| 🎯 **Dẫn chứng chính xác (Anti-Hallucination)** | Dữ liệu trả lời được tra cứu từ Vector Store địa phương đã kiểm chứng, tránh tình trạng bịa thông tin. |
| 👄 **Avatar 3D Lip-sync** | Trợ lý ảo sinh động trên điện thoại, tạo trải nghiệm tương tác trực quan sống động. |

---

## 5. LUỒNG DỮ LIỆU THỜI GIAN THỰC (SEQUENCE FLOW)

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Người Dùng
    participant App as 📱 Flutter / Web Client
    participant LK as ☁️ LiveKit Cloud
    participant VA as 🎙️ Voice Agent Worker
    participant API as 🚀 FastAPI & RAG
    participant Blaze as 🔊 Blaze AI (STT/TTS)

    User->>App: Bật mic và nói: "Đà Nẵng có món gì ngon nè?"
    App->>LK: Truyền audio stream qua WebRTC
    LK->>VA: Chuyển tiếp audio frames đến Worker
    VA->>Blaze: Gửi audio đến Blaze STT WebSocket
    Blaze-->>VA: Trả về text transcript cuối cùng
    VA->>API: Gọi ask_stream(question, mode="voice")
    API->>API: Tìm kiếm ChromaDB + Prompt Gemini Flash
    API-->>VA: Stream từng token trả lời
    VA->>VA: Cắt câu theo ngữ pháp & làm sạch (clean_for_tts)
    VA->>Blaze: Gửi câu text sang Blaze TTS WebSocket
    Blaze-->>VA: Trả về chunk audio bytes
    VA->>LK: Publish audio track vào phòng thoại
    LK->>App: Phát âm thanh qua loa thiết bị
    App->>User: Nghe thấy giọng nói Linh AI + Avatar 3D nhép môi
    
    opt Người dùng nói chen ngang (Barge-in)
        User->>App: "Khoan đã, quán nào gần biển ấy!"
        VA->>VA: Silero VAD phát hiện giọng nói
        VA->>VA: Hủy ngay lập tức lượt phát âm thanh hiện tại (< 10ms)
        VA->>User: Dừng nói ngay lập tức và chuyển sang lắng nghe câu mới
    end
```

---

## 6. HƯỚNG DẪN CÀI ĐẶT & KHỞI CHẠY

### 6.1. Yêu Cầu Môi Trường
- **Python:** 3.12 hoặc 3.14 (sử dụng trình quản lý gói `uv`).
- **Node / Bun:** Bun (hoặc Node.js >= 20).
- **Flutter:** Flutter SDK >= 3.x.
- **Tài khoản Cloud:**
  - LiveKit Cloud URL, API Key & Secret ([cloud.livekit.io](https://cloud.livekit.io/)).
  - Blaze AI API Key ([blaze.vn](https://blaze.vn/)).
  - Google Gemini API Key.

---

### 6.2. Lệnh Khởi Chạy Từng Phân Hệ (Khuyên dùng Local)

Mở 4 cửa sổ PowerShell riêng biệt trên Windows:

```powershell
# 1. Khởi chạy FastAPI Backend
cd "d:\TravelWise 1\TravelWise\apps\api"
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Khởi chạy Realtime Voice Agent
cd "d:\TravelWise 1\TravelWise\apps\voice-agent"
uv run python main.py dev

# 3. Khởi chạy Next.js Web
cd "d:\TravelWise 1\TravelWise\apps\web"
bun run dev

# 4. Khởi chạy Flutter Mobile App
cd "d:\TravelWise 1\TravelWise\apps\mobile"
flutter run -d windows
```

---

### 6.3. Khởi Chạy Với Docker Compose
Nếu muốn đóng gói chạy đồng bộ qua Docker:
```powershell
# Dừng các container chiếm cổng (nếu có)
docker stop floodinsight-api-service-1 floodinsight-frontend-1

# Khởi chạy toàn bộ hệ thống
docker compose up -d --build
```
- **Web UI:** `http://localhost:3000`
- **FastAPI Docs:** `http://localhost:8000/docs`
- **Voice Agent:** Tự động kết nối LiveKit Worker ở chế độ `start`.

---

*Tài liệu được cập nhật tự động vào tháng 11/2026 cho dự án TravelWise.*
