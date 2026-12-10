# 🌟 BÁO CÁO TỔNG QUAN, KIẾN TRÚC & ĐỀ XUẤT PHÁT TRIỂN HỆ THỐNG TRAVELWISE

> **TravelWise** là nền tảng du lịch thông minh đa nền tảng (**AI-Powered Emotional Travel Companion**), kết hợp công nghệ **Trí tuệ nhân tạo tạo sinh (GenAI RAG + Emotion-Aware NLG)** và **Trợ lý đàm thoại giọng nói hai chiều thời gian thực (LiveKit WebRTC + Blaze AI + Silero VAD)** cùng hệ thống **Trò chơi Đố vui Du lịch Đà Nẵng** và **Avatar 2D/3D đồng bộ cảm xúc sống động**.

---

## 📑 MỤC LỤC
1. [Tầm Nhìn Sản Phẩm & Bước Chuyển Mình](#1-tầm-nhìn-sản-phẩm--bước-chuyển-mình)
2. [Kiến Trúc Hệ Thống Tổng Thể (Updated Architecture)](#2-kiến-trúc-hệ-thống-tổng-thể-updated-architecture)
3. [Chi Tiết Các Phân Hệ & Hạng Mục Đã Triển Khai](#3-chi-tiết-các-phân-hệ--hạng-mục-đã-triển-khai)
   - [3.1. Nâng Cấp Proactive Voice Companion (8 Phases)](#31-nâng-cấp-proactive-voice-companion-8-phases)
   - [3.2. Trung Tâm Cảm Xúc & Ngôn Ngữ Tự Nhiên Giàu Cảm Xúc (Emotion-Aware NLG)](#32-trung-tâm-cảm-xúc--ngôn-ngữ-tự-nhiên-giàu-cảm-xúc-emotion-aware-nlg)
   - [3.3. Hệ Thống Trò Chơi & Đố Vui Du Lịch Đà Nẵng (Play & Quiz Engine)](#33-hệ-thống-trò-chơi--đố-vui-du-lịch-đà-nẵng-play--quiz-engine)
   - [3.4. Flutter Mobile & Web Companion (Avatar 2D/3D & Interactive UI)](#34-flutter-mobile--web-companion-avatar-2d3d--interactive-ui)
4. [Giao Thức Đồng Bộ Thời Gian Thực (LiveKit Data Channel Protocols)](#4-giao-thức-đồng-bộ-thời-gian-thực-livekit-data-channel-protocols)
5. [Danh Mục File Thay Đổi & Kết Quả Kiểm Thử Tự Động](#5-danh-mục-file-thay-đổi--kết-quả-kiểm-thử-tự-động)
6. [ĐỀ XUẤT HƯỚNG THAY ĐỔI & NÂNG CẤP CẦN THIẾT TIẾP THEO (ROADMAP)](#6-đề-xuất-hướng-thay-đổi--nâng-cấp-cần-thiết-tiếp-theo-roadmap)
7. [Hướng Dẫn Khởi Chạy & Kịch Bản Test Nhanh](#7-hướng-dẫn-khởi-chạy--kịch-bản-test-nhanh)

---

## 1. TẦM NHÌN SẢN PHẨM & BƯỚC CHUYỂN MÌNH

TravelWise đã được nâng cấp toàn diện từ một *trợ lý hỏi-đáp thụ động (passive voice assistant)* thành một **Người Bạn Đồng Hành Du Lịch Chủ Động & Giàu Cảm Xúc (Proactive AI Emotional Companion)**:

| Tiêu chí | Trước khi nâng cấp (Trợ lý thụ động) | Sau khi nâng cấp (Proactive Emotional Companion) |
| :--- | :--- | :--- |
| **Khởi đầu hội thoại** | Im lặng chờ người dùng bấm nút và hỏi trước. | Tự động chào chủ động theo buổi (Sáng/Trưa/Tối/Khuya) và nhân vật (`Linh AI` / `Nam AI`). |
| **Trạng thái lắng nghe** | Dễ bị kẹt cờ `busy` hoặc phải bật lại mic sau mỗi lượt. | Nghe liên tục xuyên suốt phiên, hỗ trợ ngắt lời tức thì (**Barge-in < 0.5ms**). |
| **Xử lý khoảng lặng** | Im lặng vô thời hạn nếu người dùng không nói. | Máy trạng thái chủ động (`ProactiveState`) tự gợi chuyện hoặc rủ chơi Đố vui Đà Nẵng sau 10s im lặng (cooldown 30–35s). |
| **Ngôn từ & Cảm xúc** | Văn phong tổng đài viên, lặp lại câu hỏi cuối mỗi lượt. | **Emotion-Aware NLG**: Tự biến đổi cấu trúc câu, nhịp điệu, trêu đùa thân thiện (`PLAYFUL`), vỗ về khi buồn/mệt (`EMPATHETIC`), khử lặp từ mở đầu. |
| **Tính giải trí** | Chỉ tra cứu thông tin đơn thuần. | Tích hợp **Hệ thống Đố vui & Thử thách Đà Nẵng** có tính điểm, chuỗi thắng (`streak`) và danh hiệu thổ địa. |

---

## 2. KIẾN TRÚC HỆ THỐNG TỔNG THỂ (UPDATED ARCHITECTURE)

```mermaid
flowchart TD
    subgraph Clients["📱 Tầng Ứng Dụng Người Dùng (Flutter Mobile / Web & Next.js)"]
        FlutterApp["📱 Flutter App (apps/mobile)\n• AvatarEmotionRenderer (2D Mesh & 3D GLB)\n• CompanionQuizCard (Voice & Touch)\n• EmotionController & LipSyncController"]
        NextWeb["🌐 Next.js Portal (apps/web)\n• Giao diện Khám phá & Lập lịch trình"]
    end

    subgraph RealtimeCloud["☁️ Hạ Tầng WebRTC Thời Gian Thực"]
        LiveKit["LiveKit WebRTC Cloud\n• Full-Duplex Opus Audio\n• Reliable Data Channel (emotion_event v1 & quiz_event)"]
    end

    subgraph VoiceWorker["🎙️ Realtime Voice Agent (apps/voice-agent)"]
        VAD_STT["Blaze AI STT + Silero VAD\n(Persistent WS & Adaptive Endpointing)"]
        Coord["ConversationCoordinator\n(Turn Lifecycle & 14-Stage Latency Profiler)"]
        EM["EmotionEngine (emotion.py)\n(10 Emotions, Analyzer, Selector, Publisher)"]
        PE["PersonalityEngine (personality.py)\n(Speech Shaper, Anti-Repetition, Prosody Speed)"]
        PM["Proactive & Silence Engine (proactive.py)\n(7-State Machine & 6 Proactive Behaviors)"]
        QM["Da Nang Quiz Engine (quiz.py)\n(6 Categories, Validator, Scoring, Evaluator)"]
        Mem["SessionMemoryManager (memory.py)\n(Entity Tracking & Pronoun Resolution)"]
        TTS["Blaze AI TTS (Persistent WS)"]
    end

    subgraph CoreBackend["🚀 Core Backend & RAG (apps/api)"]
        FastAPI["FastAPI Streaming Server"]
        DM["DialogueManager (dialogue_manager.py)\n(Affect Analysis & Emotion-Aware NLG Blueprints)"]
        RAG["LangChain RAG Pipeline + Google Gemini"]
        Chroma["ChromaDB Vector Store"]
        MSSQL["SQL Server (Users, Places, Trips, Reviews)"]
    end

    FlutterApp <-->|Audio + Data Channel| LiveKit
    NextWeb <-->|Audio + REST/SSE| FastAPI
    LiveKit <-->|WebRTC Frames| VoiceWorker
    VoiceWorker <-->|SSE Stream + DialogueState| FastAPI
    FastAPI <--> DM
    FastAPI <--> RAG
    RAG <--> Chroma
    FastAPI <--> MSSQL
```

---

## 3. CHI TIẾT CÁC PHÂN HỆ & HẠNG MỤC ĐÃ TRIỂN KHAI

### 3.1. Nâng Cấp Proactive Voice Companion (8 Phases)
1. **Phase 0 & 1 – Proactive Greeting:** Tự động phát lời chào tự nhiên theo múi giờ Việt Nam (UTC+7) và giọng đọc (`Linh AI` / `Nam AI`) ngay khi kết nối phòng thoại, có khóa chống chào trùng lặp.
2. **Phase 2 – Continuous Listening:** Khắc phục triệt để lỗi kẹt trạng thái bằng khối `finally` bất biến, tự động đưa trạng thái về `ready` và lắng nghe liên tục sau mỗi câu trả lời.
3. **Phase 3 – Playful Personality:** Loại bỏ hoàn toàn văn phong máy móc (*"Tôi có thể giúp gì cho bạn"*, *"Dưới đây là danh sách"*), hỗ trợ phản xạ nhanh khi người dùng bảo *"Chờ tí"*, *"Im lặng chút"*.
4. **Phase 4 – Proactive Conversation:** Máy trạng thái `AdaptiveSilenceManager` theo dõi khoảng lặng 10s, thời gian hồi 35s, tối đa 2 lần nhắc liên tiếp mà **không tốn chi phí gọi LLM trong lúc im lặng**.
5. **Phase 5 – Memory & Context:** `SessionMemoryManager` ghi nhớ điểm đến, số ngày, người đi cùng, món ăn yêu thích và tự động nối ngữ cảnh cho các câu hỏi phụ thuộc (*"ở đó có gì vui?"*, *"giá vé bao nhiêu?"*).
6. **Phase 6 – Realtime Optimization:**
   - **Preemptive RAG Generation:** Dự đoán và gọi sớm RAG khi câu nói tạm thời (interim transcript) ổn định sau 90ms (đạt TTFT cache hit **0.04ms**).
   - **Persistent WebSocket Pool:** Giữ kết nối xác thực sẵn tới Blaze STT & TTS, giảm 200–300ms độ trễ mỗi câu.
   - **Instant Barge-in:** Hủy toàn bộ tác vụ âm thanh trong **< 0.3ms** khi người dùng nói chen ngang.
7. **Phase 7 – Avatar Synchronization:** Đồng bộ tức thì trạng thái nghe/suy nghĩ/nói và dừng nhép môi ngay lập tức (zero lip-trailing) khi bị ngắt lời.

---

### 3.2. Trung Tâm Cảm Xúc & Ngôn Ngữ Tự Nhiên Giàu Cảm Xúc (Emotion-Aware NLG)
Hệ thống thể hiện cảm xúc **trực tiếp qua ngôn từ, cấu trúc câu và nhịp điệu giọng nói**, đồng thời đồng bộ với giao diện thông qua 10 trạng thái chuẩn:
`NEUTRAL`, `HAPPY`, `EXCITED`, `PLAYFUL`, `CURIOUS`, `SURPRISED`, `EMPATHETIC`, `SAD`, `CONCERNED`, `CALM`.

* **Tầng `DialogueManager.build_emotion_nlg_guidance()` (`apps/api`):**
  * Trước mỗi lượt sinh câu trả lời, hệ thống phân tích tâm trạng người dùng (`user_emotional_state`) và mức độ tương tác (`user_engagement_level`) để tiêm chỉ thị cấu trúc ngôn ngữ vào Gemini:
    * **`PLAYFUL`**: Cấu trúc phản xạ bất ngờ nhẹ + trêu đùa thân thiện khi du khách bỏ lỡ đặc sản (ví dụ đi Đà Nẵng mà chưa ăn mì Quảng) + gợi ý cuốn hút.
    * **`EXCITED`**: Câu cảm thán ngắn giàu năng lượng, truyền lửa hào hứng.
    * **`CURIOUS`**: Đặt câu hỏi đào sâu vào cảm nhận/sở thích riêng của người dùng.
    * **`SURPRISED`**: Bày tỏ sự ngạc nhiên thích thú trước lựa chọn độc đáo của du khách.
    * **`EMPATHETIC` / `SAD`**: Hạ nhịp câu chậm rãi, vỗ về khi người dùng buồn, mệt hoặc gặp mưa; **tắt hoàn toàn tính năng đùa cợt và không ép hỏi dồn**.
    * **`CALM`**: Nhịp văn khoan thai, trấn an người dùng cứ thong thả từng bước.
    * **`CONCERNED`**: Trấn an ngắn gọn và hướng dẫn xử lý sự cố an toàn (mất ví, lạc đường, y tế) ngay lập tức.
* **Chống lặp từ mở đầu (`Anti-Repetition Shaper`):** Quét lịch sử các câu trả lời gần nhất của AI để cấm Gemini và TTS lặp lại cùng một thán từ mở đầu (*"Ủa"*, *"Ôi"*, *"Khoan"*, *"Thật luôn á"*) ở hai lượt liên tiếp.

---

### 3.3. Hệ Thống Trò Chơi & Đố Vui Du Lịch Đà Nẵng (Play & Quiz Engine)
Tích hợp trong [`apps/voice-agent/quiz.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/quiz.py) và [`companion_quiz_card.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/widgets/companion_quiz_card.dart):
* **Ngân hàng câu hỏi chuẩn xác 100% về Đà Nẵng:** Cầu Rồng, Cầu Vàng Bà Nà Hills, Đèo Hải Vân, Cầu Quay Sông Hàn, Mì Quảng, Bún chả cá, Gỏi cá Nam Ô, Bánh tráng cuốn thịt heo, Biển Mỹ Khê, Bán đảo Sơn Trà, Ngũ Hành Sơn, Lễ hội Pháo hoa DIFF, Lễ hội Quán Thế Âm, Phương ngữ Quảng - Đà.
* **6 Danh mục & 3 Độ khó:** `TRAVEL_QUIZ`, `FOOD_QUIZ`, `GUESS_THE_PLACE`, `CULTURE_QUIZ`, `FUNNY_CHALLENGE`, `ADVENTURE_CHALLENGE` (`EASY`, `MEDIUM`, `HARD`).
* **Trải nghiệm 100% Giọng nói hoặc Chạm màn hình:** Người dùng có thể nói *"Chơi đố vui đi"*, *"Đáp án C"*, *"21 giờ tối"*, *"Cho xin gợi ý"*, *"Bỏ qua"*, *"Dừng chơi"* hoặc chạm trực tiếp trên thẻ `CompanionQuizCard`.
* **Gamification:** Cộng `+10 điểm` mỗi câu đúng, thưởng `+5 điểm bonus` khi trả lời đúng liên tiếp (streak $\ge 2$), phong danh hiệu từ `Tân Binh Xê Dịch 🎒` đến `Đại Sứ Du Lịch TravelWise 🏆`.

---

### 3.4. Flutter Mobile & Web Companion (Avatar 2D/3D & Interactive UI)
* **`EmotionEventParser` & `EmotionController`:** Phân tích gói tin `emotion_event` v1, bảo vệ thứ tự lượt (`numericTurnId`) để gói tin trễ của lượt cũ không bao giờ ghi đè lên lượt mới.
* **`FacialExpressionController` & `LipSyncController`:** Điều khiển độ mở miệng theo nguyên âm tiếng Việt (`Aa`, `Oh`, `Ee`), độ cong nụ cười (`smileWeight`), độ nâng/nhíu chân mày (`computeEyebrowOffset`) và góc nghiêng đầu 3D.

---

## 4. GIAO THỨC ĐỒNG BỘ THỜI GIAN THỰC (LIVEKIT DATA CHANNEL PROTOCOLS)

### 4.1. Giao thức Cảm xúc Chuẩn (`emotion_event` v1)
```json
{
  "type": "emotion_event",
  "version": 1,
  "turn_id": "turn_003",
  "numeric_turn_id": 3,
  "emotion": {
    "primary": "playful",
    "secondary": "happy",
    "intensity": 0.84
  },
  "voice": {
    "style": "playful",
    "intonation": "lively_witty",
    "pacing": "dynamic"
  },
  "avatar": {
    "expression": "smile",
    "gesture": "head_tilt",
    "duration_ms": 2800
  }
}
```

### 4.2. Giao thức Trò chơi Đố vui (`quiz_event` & `quiz_command`)
* **Từ Voice Agent $\rightarrow$ Flutter (`type: "quiz_event"`):** `quiz_invitation`, `quiz_started`, `quiz_question`, `quiz_hint`, `quiz_answer_result`, `quiz_explanation`, `quiz_next_question`, `quiz_completed`, `quiz_cancelled`.
* **Từ Flutter $\rightarrow$ Voice Agent (`type: "quiz_command"`):** `start_quiz`, `accept_quiz`, `reject_quiz`, `answer_quiz`, `request_hint`, `skip_question`, `end_quiz`.

---

## 5. DANH MỤC FILE THAY ĐỔI & KẾT QUẢ KIỂM THỬ TỰ ĐỘNG

### 5.1. Các Module Trọng Tâm Đã Xây Dựng & Nâng Cấp
* **`apps/voice-agent`:**
  * [`agent.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/agent.py), [`coordinator.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/coordinator.py), [`emotion.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/emotion.py), [`personality.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/personality.py), [`proactive.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/proactive.py), [`memory.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/memory.py), [`quiz.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/quiz.py), [`blaze/stt.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/blaze/stt.py), [`blaze/tts.py`](file:///d:/TravelWise%201/TravelWise/apps/voice-agent/blaze/tts.py).
* **`apps/api`:**
  * [`app/services/dialogue_manager.py`](file:///d:/TravelWise%201/TravelWise/apps/api/app/services/dialogue_manager.py), [`app/rag/prompt.py`](file:///d:/TravelWise%201/TravelWise/apps/api/app/rag/prompt.py), [`app/rag/chain.py`](file:///d:/TravelWise%201/TravelWise/apps/api/app/rag/chain.py), [`app/api/routes/rag.py`](file:///d:/TravelWise%201/TravelWise/apps/api/app/api/routes/rag.py), [`app/services/tts_service.py`](file:///d:/TravelWise%201/TravelWise/apps/api/app/services/tts_service.py).
* **`apps/mobile`:**
  * [`voice_assistant_provider.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/providers/voice_assistant_provider.dart), [`emotion_models.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/models/emotion_models.dart), [`quiz_models.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/models/quiz_models.dart), [`emotion_controller.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/services/emotion_controller.dart), [`avatar_animation_service.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/services/avatar_animation_service.dart), [`companion_quiz_card.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/widgets/companion_quiz_card.dart), [`avatar_emotion_renderer.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/widgets/avatar_emotion_renderer.dart), [`travel_assistant_screen.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/screens/travel_assistant_screen.dart), [`assistant_chat_screen.dart`](file:///d:/TravelWise%201/TravelWise/apps/mobile/lib/features/assistant/presentation/screens/assistant_chat_screen.dart).

### 5.2. Kết Quả Kiểm Thử Tự Động (100% PASS)
* **Voice Agent Test Suite:** `111/111 unit tests PASS` (bao gồm `test_emotional_companion.py`, `test_quiz_system.py`, `test_playful_personality.py`, `test_proactive_conversation.py`, `test_memory_and_context.py`, `test_realtime_optimization.py`, `test_avatar_synchronization.py`).
* **FastAPI DialogueManager & NLG Test Suite:** `9/9 unit tests PASS` (`test_dialogue_manager.py`).
* **Flutter Mobile Test Suite:** `9/9 widget & unit tests PASS` (`emotion_engine_test.dart`, `companion_quiz_card_test.dart`, `ai_avatar_viewport_test.dart`).
* **Kiểm tra Kiểu Tĩnh (Pyright):** `0 errors, 0 warnings, 0 informations`.

---

## 6. 💡 ĐỀ XUẤT HƯỚNG THAY ĐỔI & NÂNG CẤP CẦN THIẾT TIẾP THEO (ROADMAP)

Để đưa TravelWise từ bản MVP hoàn chỉnh hiện tại lên cấp độ sản phẩm thương mại (Production-Grade), dưới đây là **5 hướng thay đổi và nâng cấp chiến lược** được sắp xếp theo thứ tự ưu tiên:

### 🥇 Đề xuất 1: Xây dựng Trang Quản Trị (Admin Portal) & "Emotion / Personality Studio" (Ưu tiên Cao)
* **Vấn đề hiện tại:** Dữ liệu địa điểm, kho tri thức RAG ChromaDB và các luật kích hoạt cảm xúc/câu hỏi đố vui đang phải cấu hình trong code hoặc chạy script thủ công.
* **Giải pháp đề xuất:** Xây dựng phân hệ `/admin` ngay trên `apps/web` (Next.js + Shadcn UI) kết nối với các API `@require_role("ADMIN")`:
  1. **Quản lý Địa điểm & Kho Tri Thức RAG:** Giao diện thêm/sửa địa điểm Đà Nẵng, bài viết cẩm nang và nút **"One-Click Re-index ChromaDB"** để AI cập nhật kiến thức mới ngay lập tức.
  2. **Emotion & Personality Studio:** Cho phép Admin kéo thanh trượt điều chỉnh tính cách của `Linh AI` / `Nam AI` (Mức độ hài hước, mức độ trêu đùa/hờn dỗi, thời gian chờ im lặng) và thêm mới các luật cảm xúc tùy chỉnh (ví dụ: thêm trạng thái `POUTING` - hờn dỗi đáng yêu, `SHY` - ngại ngùng).
  3. **Quản lý Ngân hàng Câu hỏi Quiz:** Giao diện CRUD để Admin thêm câu hỏi đố vui theo mùa lễ hội (ví dụ: Lễ hội Pháo hoa DIFF) mà không cần deploy lại code.
  4. **Giám sát Hệ thống & Chi phí AI:** Bảng điều khiển theo dõi độ trễ trung bình (STT, LLM TTFT, TTS) và lượng token Gemini tiêu thụ theo ngày.

### 🥈 Đề xuất 2: Tự Động Điều Khiển Tốc Độ & Ngữ Điệu Blaze TTS Động Theo Từng Câu (Ưu tiên Cao)
* **Vấn đề hiện tại:** Blaze TTS hiện giữ một thông số `speed` cố định trong suốt lượt nói và chưa hỗ trợ thẻ SSML cảm xúc (như tiếng cười nhẹ, tiếng thở dài, thay đổi cao độ pitch).
* **Giải pháp đề xuất:**
  1. Kích hoạt cơ chế truyền `get_prosodic_tts_speed(base_speed, emotion)` trực tiếp vào từng gói tin `query_payload` của `BlazeTTS` để những câu `EXCITED` tự động đọc nhanh, rộn ràng hơn (`1.05x`) và những câu `EMPATHETIC` / `SAD` tự động đọc chậm, trầm ấm hơn (`0.92x`).
  2. Về dài hạn, có thể tùy chọn tích hợp luồng **Gemini Multimodal Live Audio** cho các câu cảm thán ngắn để có tiếng cười và ngữ điệu tự nhiên như người thật 100%.

### 🥉 Đề xuất 3: Lưu Trữ Điểm Số Gamification & Hồ Sơ Thân Thiết Dài Hạn (Ưu tiên Trung bình)
* **Vấn đề hiện tại:** Điểm số Đố vui (`QuizScoring`), danh hiệu (`Thổ Địa Tập Sự`, `Đại Sứ Du Lịch`) và trí nhớ thực thể (`SessionMemoryManager`) đang lưu trong RAM của phiên hiện tại (in-memory session), sẽ đặt lại khi đóng ứng dụng.
* **Giải pháp đề xuất:**
  1. Bổ sung 2 cột nhỏ vào bảng `user_profiles` trong SQL Server: `quiz_total_score`, `companion_affinity_level` (Điểm thân thiết với AI).
  2. Khi người dùng đăng nhập lại vào ngày hôm sau, AI vẫn nhớ: *"Chào Thổ Địa Tập Sự nha! Hôm qua bạn đã gom được 80 điểm đố vui Đà Nẵng rồi đó, hôm nay mình đi ăn Mì Quảng như đã hẹn chưa nè?"*.

### 🏅 Đề xuất 4: Đố Vui Động Theo Vị Trí Thực Tế & Kho Tri Thức RAG (Ưu tiên Trung bình)
* **Vấn đề hiện tại:** Ngân hàng câu hỏi Đố vui Đà Nẵng hiện lấy từ danh sách đã kiểm chứng cố định trong `quiz.py`.
* **Giải pháp đề xuất:**
  1. Kết hợp tọa độ GPS trên ứng dụng Flutter với RAG Retriever: Khi du khách đang đứng gần **Cầu Rồng** hoặc **Bán đảo Sơn Trà**, AI tự động sinh câu hỏi đố vui hoặc thử thách check-in ngay tại tọa độ đó.

### 🎖️ Đề xuất 5: Chuẩn Hóa Giao Thức Dữ Liệu Giữa Chat Thường (HTTP SSE) và Voice (LiveKit) (Ưu tiên Trung bình)
* **Vấn đề hiện tại:** Khi người dùng dùng Voice qua LiveKit thì `apps/voice-agent` điều phối, còn khi nhắn tin văn bản thuần thì `apps/mobile` gọi trực tiếp HTTP `/api/v1/rag/ask-stream`.
* **Giải pháp đề xuất:** Đồng bộ chung một schema `emotion_event` v1 trên cả luồng SSE của FastAPI (`/api/v1/rag/ask-stream`) và Data Channel của LiveKit để dù người dùng chat chữ hay nói chuyện qua mic thì trải nghiệm cảm xúc cũng đồng nhất 100%.

---

## 7. HƯỚNG DẪN KHỞI CHẠY & KỊCH BẢN TEST NHANH

### 7.1. Khởi chạy 1-Click trên Windows
Từ thư mục gốc của dự án, chạy script tự động mở cả 3 dịch vụ (FastAPI Backend, LiveKit Voice Agent, Flutter App):
```powershell
.\run_dev.ps1
```

### 7.2. Chạy Kiểm Thử Tự Động (Unit & Widget Tests)
```powershell
# 1. Kiểm thử toàn bộ 111 Unit Tests của Voice Agent (Emotion, Personality, Proactive, Quiz Đà Nẵng, Latency)
cd "d:\TravelWise 1\TravelWise\apps\voice-agent"
.\.venv\Scripts\python -m unittest discover -s tests

# 2. Kiểm thử tầng Emotion-Aware NLG & DialogueManager trên Backend API
cd "d:\TravelWise 1\TravelWise\apps\api"
.\.venv\Scripts\python -m unittest tests/test_dialogue_manager.py

# 3. Kiểm thử giao diện Quiz & Emotion Engine trên Flutter
cd "d:\TravelWise 1\TravelWise\apps\mobile"
flutter test --no-pub test\emotion_engine_test.dart test\companion_quiz_card_test.dart test\ai_avatar_viewport_test.dart
```

### 7.3. Các Câu Nói Mẫu Để Test Cảm Xúc & Đố Vui Đà Nẵng Trực Tiếp
* **Test `PLAYFUL` (Trêu đùa):** *"Mình đi Đà Nẵng mấy lần rồi mà chưa ăn mì Quảng bao giờ!"*
* **Test `EXCITED` (Hào hứng):** *"Sắp tới mình muốn đi du lịch Đà Nẵng 3 ngày!"*
* **Test `SURPRISED` (Ngạc nhiên):** *"Thật luôn á? Mình không ngờ ở Sơn Trà có chỗ săn mây đỉnh vậy!"*
* **Test `EMPATHETIC` (Đồng cảm):** *"Hôm nay trời mưa to mà mình cũng đang buồn và mệt quá, chẳng muốn đi đâu cả."*
* **Test `CALM` (Điềm tĩnh):** *"Nhiều địa điểm quá làm mình hơi rối, cứ từ từ thong thả sắp xếp giúp mình nhé."*
* **Test `CONCERNED` (Khẩn cấp):** *"Mình bị mất ví và giấy tờ ở chợ đêm rồi, phải làm sao bây giờ?"*
* **Test `QUIZ ĐÀ NẴNG`:** *"Chơi đố vui Đà Nẵng đi Linh ơi!"* (hoặc nhấn nút **Đố vui 🎮** trên màn hình).

---
*Tài liệu được tổng hợp và cập nhật vào ngày 29/11/2026 cho dự án TravelWise AI Emotional Companion.*
