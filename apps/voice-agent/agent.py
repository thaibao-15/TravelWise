import asyncio
from datetime import datetime, timezone
import json
import logging
import math
import random
import re
import struct
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from livekit import rtc
from livekit.agents import JobContext, stt, vad
from livekit.plugins import silero

from blaze import BlazeSTT, BlazeTTS
from config import config
from coordinator import ConversationCoordinator
from emotion import EmotionManager, EmotionPublisher, EmotionState
from memory import SessionMemoryManager
from personality import CompanionTone, PersonalityConfig, PersonalityEngine
from proactive import AdaptiveSilenceManager, ProactiveDialogueManager
from quiz import (
    AnswerEvaluator,
    QuizConversationState,
    QuizEventType,
    QuizManager,
    QuizSessionState,
    QuizTurnOutput,
)
from services.rag_client import TravelWiseRAGClient

logger = logging.getLogger("travelwise.voice-agent")


def _patch_livekit_ffi_queue() -> None:
    """Safe patch on pure Python FfiQueue class so it doesn't spam 'Event loop is closed'
    when an event loop terminates, and prunes subscribers whose event loops are closed.
    CRITICAL: Never touch or access FfiClient.instance at module level! Accessing FfiClient
    at import time initializes the native C++ DLL in the supervisor process before fork/spawn,
    which corrupts the child job process and causes 'timed out waiting for ReadyForRoomEventRequest'.
    """
    try:
        from livekit.rtc._ffi_client import FfiQueue

        orig_put = FfiQueue.put

        def safe_put(self, item) -> None:
            with self._lock:
                to_remove = []
                for idx, (queue, loop, filter_fn) in enumerate(self._subscribers):
                    if loop.is_closed():
                        to_remove.append(idx)
                        continue
                    if filter_fn is not None:
                        try:
                            if not filter_fn(item):
                                continue
                        except Exception:
                            pass
                    try:
                        loop.call_soon_threadsafe(queue.put_nowait, item)
                    except RuntimeError as exc:
                        if "Event loop is closed" in str(exc):
                            to_remove.append(idx)
                        else:
                            logging.getLogger("livekit").debug("error putting to queue: %s", exc)
                    except Exception as exc:
                        logging.getLogger("livekit").debug("error putting to queue: %s", exc)
                if to_remove:
                    for idx in reversed(to_remove):
                        self._subscribers.pop(idx)

        FfiQueue.put = safe_put
        logger.debug("Đã áp dụng safe FfiQueue class patch cho LiveKit RTC.")
    except Exception as exc:
        logger.debug("Không thể patch LiveKit FfiQueue class: %s", exc)


_patch_livekit_ffi_queue()


def generate_test_tone_frames(
    frequency: float = 440.0,
    duration: float = 0.6,
    sample_rate: int = 24000,
    amplitude: float = 0.25,
) -> List[rtc.AudioFrame]:
    """Generate 20ms synthetic PCM audio frames for smoke-testing WebRTC audio transmission."""
    frame_duration = 0.02  # 20ms chunks standard for WebRTC
    samples_per_frame = int(sample_rate * frame_duration)
    total_frames = int(duration / frame_duration)

    frames: List[rtc.AudioFrame] = []
    total_samples = 0

    for _ in range(total_frames):
        pcm_bytes = bytearray()
        for _ in range(samples_per_frame):
            sample_val = int(amplitude * 32767 * math.sin(2 * math.pi * frequency * total_samples / sample_rate))
            pcm_bytes.extend(struct.pack("<h", sample_val))
            total_samples += 1

        frame = rtc.AudioFrame(
            data=bytes(pcm_bytes),
            sample_rate=sample_rate,
            num_channels=1,
            samples_per_channel=samples_per_frame,
        )
        frames.append(frame)

    return frames


def extract_conversation_id(room_name: str, metadata_str: Optional[str] = None) -> Optional[int]:
    """Extract conversation_id from participant metadata JSON or room name format."""
    if metadata_str:
        try:
            data = json.loads(metadata_str)
            if "conversation_id" in data and data["conversation_id"] is not None:
                return int(data["conversation_id"])
        except Exception:
            pass

    if room_name.startswith("travelwise_conv_"):
        suffix = room_name[len("travelwise_conv_") :]
        if suffix.isdigit():
            return int(suffix)

    return None


def extract_user_id(participant: rtc.RemoteParticipant) -> Optional[int]:
    """Extract user_id from participant metadata JSON or identity prefix."""
    if participant.metadata:
        try:
            data = json.loads(participant.metadata)
            if "user_id" in data and data["user_id"] is not None:
                return int(data["user_id"])
        except Exception:
            pass

    if participant.identity.startswith("user_"):
        suffix = participant.identity[len("user_") :]
        if suffix.isdigit():
            return int(suffix)

    return None


async def send_room_data(room: Optional[rtc.Room], payload: dict) -> None:
    """Send JSON data packet reliably to all room participants."""
    try:
        if room and room.local_participant:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            await room.local_participant.publish_data(raw, reliable=True)
    except Exception as exc:
        logger.debug("Không thể gửi data packet đến phòng: %s", exc)



def generate_proactive_greeting(
    speaker_id: Optional[str] = None,
    hour: Optional[int] = None,
) -> str:
    """Generate a dynamic, playful, context-aware opening greeting.

    Adapts naturally by time of day and companion persona (Nam AI or Linh AI).
    Avoids robotic greetings, generic corporate phrasing, and repetitive scripts.
    """
    if hour is None:
        # Vietnam local time (UTC+7)
        hour = (datetime.now(timezone.utc).hour + 7) % 24

    is_male_voice = "-nam-" in (speaker_id or "").lower()
    persona = "Nam" if is_male_voice else "Linh"
    persona_full = f"{persona} AI"

    # Morning (5h00 - 10h59)
    if 5 <= hour < 11:
        options = [
            f"Chào buổi sáng! Mình là {persona_full} đây. Sáng nay bạn đã làm ly cà phê nào chưa, hay đang lên kèo khám phá nơi nào nè?",
            f"Chào bạn nhé, ngày mới tràn đầy năng lượng nha! {persona} đã sẵn sàng rồi, hôm nay chúng mình cùng săn quán ăn sáng ngon hay vi vu đi đâu đây?",
            f"Hello buổi sáng! Mình là {persona_full}, bạn đồng hành của bạn đây. Hôm nay trời đẹp lắm, bạn đã có kế hoạch đi đâu chưa nè?",
        ]
    # Noon / Afternoon (11h00 - 16h59)
    elif 11 <= hour < 17:
        options = [
            f"Chào bạn nha! {persona_full} đã có mặt rồi đây. Tầm này bụng đã réo chưa nè, bạn muốn tìm quán ăn ngon hay cùng mình lên lịch trình vi vu?",
            f"Alo alo! {persona} chào bạn nhé. Hôm nay bạn đang muốn vi vu hóng gió, tìm chỗ sống ảo hay chuẩn bị cho chuyến đi tiếp theo nè?",
            f"Chào bạn! Mình là {persona_full} đây. Đang nghỉ trưa hay rảnh rỗi thế này, chúng mình cùng bàn chuyện đi chơi nhé?",
        ]
    # Evening / Night (17h00 - 22h59)
    elif 17 <= hour < 23:
        options = [
            f"Chào bạn nhé! Buổi tối chill chill thế này, bạn muốn {persona} gợi ý quán ăn tối, cà phê ngắm cảnh hay lên lịch trình vi vu nè?",
            f"Tối ấm áp nhé bạn ơi! Mình là {persona_full} đây. Hôm nay có địa điểm nào làm bạn tò mò, hay muốn cùng mình săn đồ ăn vặt đêm không?",
            f"Hello bạn! {persona} đây rồi. Tối nay mình cùng bàn kèo du lịch hay tìm chỗ dạo mát ngắm phố phường nào?",
        ]
    # Late night (23h00 - 4h59)
    else:
        options = [
            f"Cú đêm ơi, {persona_full} vẫn thức đồng hành cùng bạn đây! Giờ này bạn đang thèm đi biển, nhớ đồ ăn ngon hay chuẩn bị lịch trình bí mật nè?",
            f"Chào bạn nha, giờ này chưa ngủ là chuẩn bị có kèo du lịch lớn đúng không? {persona} đang sẵn sàng nghe bạn chia sẻ đây nè!",
        ]

    return random.choice(options)


def clean_for_tts(text: str) -> str:
    """Sanitize text before sending to TTS engine so speech sounds natural, authentic, and human-like."""
    if not text:
        return ""
    # Remove markdown code blocks and inline code
    cleaned = re.sub(r"```[\s\S]*?```", "", text)
    cleaned = re.sub(r"`[^`]*`", "", cleaned)
    # Convert markdown links [text](url) -> text
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    # Remove bare URLs
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    # Remove markdown headers: # Header
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    # Remove bullet markers: *, -, +, >, or numbered bullets like 1. or 1) at start of lines
    cleaned = re.sub(r"^\s*[-*+>]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*\d+[\.\)]\s+", "", cleaned, flags=re.MULTILINE)
    # Remove inline bold/italic marks: **text** or *text* or __text__ or _text_
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"__([^_]+)__", r"\1", cleaned)
    cleaned = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", cleaned)
    # Remove leftover asterisks, hashes, tildes, backticks, pipes
    cleaned = re.sub(r"[*~_#|`]", " ", cleaned)
    # Remove emojis (pictographs & symbols that cause TTS to stumble)
    cleaned = re.sub(
        r"[\U00010000-\U0010ffff]|[\u2600-\u27bf]|[\ud83c-\ud83e][\ud000-\udfff]",
        "",
        cleaned,
    )
    # Normalize multiple whitespace/newlines to a single space
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


async def speak_sentence(
    sentence: str,
    blaze_tts: BlazeTTS,
    audio_source: rtc.AudioSource,
    coordinator: ConversationCoordinator,
    turn_id: int,
    room: Optional[rtc.Room] = None,
) -> bool:
    """Synthesize and push audio frames for one sentence. Returns False if interrupted."""
    clean_text = clean_for_tts(sentence)
    if not clean_text:
        return True

    if not coordinator.is_turn_valid(turn_id):
        return False

    try:
        logger.debug("🔊 [Blaze TTS] Tổng hợp câu lượt %d: '%s'", turn_id, clean_text)
        coordinator.record_tts_request_started(turn_id)
        chunked_stream = blaze_tts.synthesize(clean_text)

        first_audio_frame = True
        async for audio_event in chunked_stream:
            # Check turn validity on every audio frame to cancel instantaneously
            if not coordinator.is_turn_valid(turn_id):
                logger.info("🛑 [Turn %d Interrupted] Hủy phát câu giữa chừng: '%s'", turn_id, clean_text[:40])
                return False

            if first_audio_frame:
                first_audio_frame = False
                coordinator.record_tts_first_audio(turn_id)
                if room:
                    await send_room_data(room, {
                        "type": "state",
                        "state": "speaking",
                        "text": "Đang trả lời...",
                    })

            await audio_source.capture_frame(audio_event.frame)

        return True

    except asyncio.CancelledError:
        return False
    except Exception as exc:
        logger.error("❌ Lỗi khi phát câu TTS lượt %d: %s", turn_id, exc)
        return False


_HESITATION_SUFFIXES = (
    "và", "nhưng", "hoặc", "hay", "vì", "nên", "mà", "thì", "là", "ở",
    "tại", "với", "của", "cho", "để", "rằng", "khi", "nếu", "từ", "đến",
    "như", "về", "trong", "cùng", "and", "or", "but", "because", "with", "at", "in", "to",
)

_COMPLETION_PARTICLES = (
    "không", "hả", "chưa", "nhỉ", "nhé", "nào", "sao", "ạ", "đâu", "gì",
    "mấy", "thế", "đi", "nha", "vậy", "rồi", "ơi", "thôi", "được", "luôn",
    "please", "right", "now", "thanks", "thank you",
)

_STANDALONE_SHORT_UTTERANCES = {
    "chào", "xin chào", "hello", "hi", "alo", "cảm ơn", "cam on", "thanks",
    "ok", "oke", "được", "đúng rồi", "đồng ý", "lưu ngay", "hoàn tác",
}


def compute_adaptive_endpoint_delay(text: str) -> float:
    """Compute context-aware VAD endpoint debounce delay (seconds).

    Handles:
    1. Mid-sentence thinking pause (ends with conjunction/preposition) -> 0.36s
    2. Clear completion particle or question punctuation -> 0.035s
    3. Very short fragment (<= 2 words, non-standalone) -> 0.24s (protects slow speakers)
    4. Standard complete clause (>= 3 words) -> 0.065s
    """
    clean = (text or "").strip()
    if not clean:
        return 0.18

    lower = clean.lower()
    has_terminal_punct = lower.endswith(("?", ".", "!"))
    stripped_punct = re.sub(r"[?!.,;:—–]+$", "", lower).strip()
    words = stripped_punct.split()
    if not words:
        return 0.18

    last_word = words[-1]

    # 1. User is pausing mid-thought after a conjunction or preposition
    if not has_terminal_punct and last_word in _HESITATION_SUFFIXES:
        return 0.36

    # 2. User ended with explicit question/completion particle or terminal punctuation
    if has_terminal_punct or any(stripped_punct.endswith(p) for p in _COMPLETION_PARTICLES):
        return 0.035

    # 3. Standalone short utterance ("xin chào", "cảm ơn", "đúng rồi")
    if stripped_punct in _STANDALONE_SHORT_UTTERANCES:
        return 0.045

    # 4. Very short fragment (1-2 words) -> give slow speakers extra breathing room
    if len(words) <= 2:
        return 0.24

    # 5. Normal multi-word conversational clause
    return 0.065


class PreemptiveRAGSession:
    """Speculatively prefetches RAG stream events on high-confidence partial transcripts.

    Never emits audio or assistant transcripts until end-of-turn is confirmed.
    Immediately cancels if user continues speaking and transcript changes.
    """

    def __init__(
        self,
        question: str,
        normalized_question: str,
        rag_client: TravelWiseRAGClient,
        conversation_id: Optional[int],
        user_id: Optional[int],
    ) -> None:
        self.question = question
        self.normalized_question = normalized_question
        self._rag_client = rag_client
        self._conversation_id = conversation_id
        self._user_id = user_id
        self._queue: asyncio.Queue[Optional[Dict[str, Any]]] = asyncio.Queue()
        self.request_started_ts: float = time.perf_counter()
        self.first_token_ts: Optional[float] = None
        self.cancelled: bool = False
        self._task: Optional[asyncio.Task] = None

    def start(self, coordinator: ConversationCoordinator) -> None:
        self.request_started_ts = time.perf_counter()
        self._task = asyncio.create_task(self._worker(), name=f"Preemptive.RAG.{self.normalized_question[:20]}")
        coordinator.register_preemptive_task(self._task)

    def cancel(self) -> None:
        self.cancelled = True
        if self._task and not self._task.done():
            self._task.cancel()
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass

    async def _worker(self) -> None:
        try:
            stream = self._rag_client.ask_stream(
                question=self.question,
                conversation_id=self._conversation_id,
                user_id=self._user_id,
                mode="voice",
                timeout=25.0,
            )
            async for ev in stream:
                if self.cancelled:
                    break
                if ev.get("type") == "token" and self.first_token_ts is None:
                    self.first_token_ts = time.perf_counter()
                await self._queue.put(ev)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.debug("Preemptive RAG prefetch stopped: %s", exc)
            if not self.cancelled:
                await self._queue.put({"type": "error", "message": str(exc)})
        finally:
            await self._queue.put(None)

    async def iter_events(self) -> AsyncGenerator[Dict[str, Any], None]:
        while True:
            ev = await self._queue.get()
            if ev is None:
                break
            yield ev


async def stream_and_speak_rag_response(
    question: str,
    turn_id: int,
    coordinator: ConversationCoordinator,
    rag_client: TravelWiseRAGClient,
    blaze_tts: BlazeTTS,
    audio_source: rtc.AudioSource,
    room: Optional[rtc.Room] = None,
    user_id: Optional[int] = None,
    preemptive_session: Optional[PreemptiveRAGSession] = None,
    personality_engine: Optional[PersonalityEngine] = None,
    silence_mgr: Optional[AdaptiveSilenceManager] = None,
    memory_mgr: Optional[SessionMemoryManager] = None,
    emotion_mgr: Optional[EmotionManager] = None,
    emotion_pub: Optional[EmotionPublisher] = None,
) -> None:
    """Stream LLM response tokens, split into grammatical sentences, and stream to Blaze TTS with minimal latency."""
    logger.info(
        "🧠 [RAG Stream] Bắt đầu stream câu hỏi lượt %d: '%s' (conv_id=%s, user_id=%s, preemptive=%s)",
        turn_id,
        question,
        coordinator.conversation_id,
        user_id,
        preemptive_session is not None,
    )

    # 1. Notify room that AI is analyzing / thinking
    if room:
        await send_room_data(room, {
            "type": "state",
            "state": "analyzing",
            "text": "Đang suy nghĩ câu trả lời...",
        })

    sentence_delimiters = re.compile(r"([.!?\n]+(?:\s+|$))")
    clause_delimiters = re.compile(r"([,;:—–]+(?:\s+|$))")
    early_first_chunk_words = 5
    subsequent_chunk_words = 20
    buffer = ""
    full_answer_parts: List[str] = []
    first_chunk_recorded = False
    sentence_queue: asyncio.Queue[Optional[asyncio.Queue[Optional[rtc.AudioFrame]]]] = asyncio.Queue()
    sentence_idx = 0
    stream_failed = False

    def is_trip_planning_query(q: str) -> bool:
        low = q.lower()
        has_action = any(w in low for w in ["tạo", "lên", "lập", "gợi ý", "xây dựng", "thiết kế", "cho mình", "cho tôi"])
        has_trip = any(w in low for w in ["lịch trình", "kế hoạch", "chuyến đi", "tour", "hành trình"])
        return (has_action and has_trip) or ("lịch trình" in low) or ("kế hoạch" in low)

    is_planning = is_trip_planning_query(question)

    def build_planning_wait_sentence(q: str) -> str:
        low = q.lower()
        is_male_voice = "-nam-" in (blaze_tts.speaker_id or "").lower()
        persona = "Nam" if is_male_voice else "Linh"
        city_map = {
            "đà nẵng": "Đà Nẵng",
            "da nang": "Đà Nẵng",
            "hội an": "Hội An",
            "hoi an": "Hội An",
            "huế": "Huế",
            "hue": "Huế",
            "đà lạt": "Đà Lạt",
            "da lat": "Đà Lạt",
            "nha trang": "Nha Trang",
            "phú quốc": "Phú Quốc",
            "phu quoc": "Phú Quốc",
            "hà nội": "Hà Nội",
            "ha noi": "Hà Nội",
            "hồ chí minh": "Thành phố Hồ Chí Minh",
            "sài gòn": "Sài Gòn",
            "quy nhơn": "Quy Nhơn",
            "vũng tàu": "Vũng Tàu",
            "hạ long": "Hạ Long",
            "sapa": "Sa Pa",
            "sa pa": "Sa Pa",
            "ninh bình": "Ninh Bình",
        }
        matched_city = next((name for key, name in city_map.items() if key in low), None)
        day_match = re.search(r"(\d+)\s*(?:ngày|ngay)", low)
        days_str = f" {day_match.group(1)} ngày" if day_match else ""
        if matched_city:
            return f"Dạ được chứ! Bạn chờ {persona} một chút nhé, {persona} đang thiết kế lịch trình khám phá {matched_city}{days_str} thật chi tiết và hợp lý nhất cho bạn đây."
        return f"Dạ được chứ! Bạn chờ {persona} một chút nhé, {persona} đang sắp xếp các địa điểm và thiết kế lịch trình chi tiết cho chuyến đi của bạn ngay đây."

    def is_contradictory_planning_sentence(s: str) -> bool:
        if not is_planning:
            return False
        lower_s = s.lower()
        return any(p in lower_s for p in ["chưa có thông tin", "không có thông tin", "không tìm thấy", "chưa tìm thấy"])

    def enqueue_sentence(s_text: str) -> None:
        nonlocal sentence_idx
        clean_s = clean_for_tts(s_text)
        if not clean_s or not coordinator.is_turn_valid(turn_id):
            return

        sentence_idx += 1
        curr_idx = sentence_idx
        if curr_idx == 1:
            coordinator.record_tts_request_started(turn_id)
        s_audio_q: asyncio.Queue[Optional[rtc.AudioFrame]] = asyncio.Queue()
        sentence_queue.put_nowait(s_audio_q)

        async def synthesize_worker():
            try:
                if not coordinator.is_turn_valid(turn_id):
                    await s_audio_q.put(None)
                    return
                logger.debug("🔊 [Blaze TTS Pipelined] Pre-synthesizing sentence #%d: '%s'", curr_idx, clean_s[:40])
                chunked_stream = blaze_tts.synthesize(clean_s)
                async for audio_event in chunked_stream:
                    if not coordinator.is_turn_valid(turn_id):
                        break
                    await s_audio_q.put(audio_event.frame)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.error("❌ Lỗi pre-synthesis câu #%d: %s", curr_idx, exc)
            finally:
                await s_audio_q.put(None)

        producer_task = asyncio.create_task(synthesize_worker(), name=f"TTS.Producer.Turn-{turn_id}.S-{curr_idx}")
        coordinator.register_task(producer_task)

    async def emit_and_enqueue_sentence(s_text: str) -> None:
        if personality_engine:
            active_emo = emotion_mgr.current_emotion.value if emotion_mgr else "playful"
            recent_ai = (
                [t.text for t in memory_mgr.recent_turns if t.role == "assistant"]
                if memory_mgr
                else None
            )
            sanitized = personality_engine.shape_emotion_aware_speech(
                s_text,
                emotion=active_emo,
                recent_assistant_texts=recent_ai,
            )
        else:
            sanitized = s_text
        clean_s = clean_for_tts(sanitized)
        if not clean_s or not coordinator.is_turn_valid(turn_id):
            return
        if is_contradictory_planning_sentence(clean_s):
            logger.info("🛑 [Turn %d] Bỏ qua câu trả lời mâu thuẫn khi đang tạo lịch trình: '%s'", turn_id, clean_s)
            return
        full_answer_parts.append(clean_s)
        if room:
            await send_room_data(room, {
                "type": "transcript",
                "role": "assistant",
                "text": " ".join(full_answer_parts),
                "is_final": False,
            })
        enqueue_sentence(clean_s)

    # Background worker that plays synthesized audio frames sequentially with ZERO inter-sentence gap
    async def tts_playback_worker() -> None:
        first_audio_frame = True
        while True:
            s_audio_q = await sentence_queue.get()
            if s_audio_q is None:
                sentence_queue.task_done()
                break

            if not coordinator.is_turn_valid(turn_id):
                sentence_queue.task_done()
                break

            while True:
                frame = await s_audio_q.get()
                if frame is None:
                    s_audio_q.task_done()
                    break

                if not coordinator.is_turn_valid(turn_id):
                    s_audio_q.task_done()
                    break

                if first_audio_frame:
                    first_audio_frame = False
                    coordinator.record_tts_first_audio(turn_id)
                    if room:
                        await send_room_data(room, {
                            "type": "state",
                            "state": "speaking",
                            "text": "Đang trả lời...",
                        })
                        if coordinator._current_metrics:
                            await send_room_data(room, {
                                "type": "latency_metrics",
                                "metrics": coordinator._current_metrics.to_dict(),
                            })

                await audio_source.capture_frame(frame)
                s_audio_q.task_done()

            sentence_queue.task_done()
            if not coordinator.is_turn_valid(turn_id):
                break

    tts_task = asyncio.create_task(tts_playback_worker(), name=f"TTS.Playback.Turn-{turn_id}")
    coordinator.register_task(tts_task)

    if is_planning and coordinator.is_turn_valid(turn_id):
        coordinator.record_llm_request_started(turn_id)
        coordinator.record_llm_first_chunk(turn_id)
        first_chunk_recorded = True
        wait_sentence = build_planning_wait_sentence(question)
        await emit_and_enqueue_sentence(wait_sentence)
        # Immediately dispatch TRIGGER_GENERATION metadata and excited avatar emotion
        if room:
            if emotion_mgr and emotion_pub:
                em_ev = emotion_mgr.set_explicit_emotion(
                    turn_id=turn_id,
                    primary=EmotionState.EXCITED,
                    secondary=EmotionState.HAPPY,
                    intensity=0.90,
                )
                await emotion_pub.publish(room, em_ev)
            else:
                await send_room_data(room, {
                    "type": "emotion",
                    "emotion": "excited",
                    "speaking_style": "warm_friendly",
                })
            await send_room_data(room, {
                "type": "metadata",
                "conversation_id": coordinator.conversation_id,
                "planning_context": None,
                "planning_status": "ready_to_generate",
                "is_ready_to_generate": True,
                "planning_action": "TRIGGER_GENERATION",
                "media": [],
            })

    try:
        if preemptive_session is not None and not preemptive_session.cancelled:
            coordinator.record_llm_request_started(turn_id, timestamp=preemptive_session.request_started_ts)
            if preemptive_session.first_token_ts is not None:
                first_chunk_recorded = True
                coordinator.record_llm_first_chunk(turn_id, timestamp=preemptive_session.first_token_ts)
            token_stream = preemptive_session.iter_events()
        else:
            coordinator.record_llm_request_started(turn_id)
            token_stream = rag_client.ask_stream(
                question=question,
                conversation_id=coordinator.conversation_id,
                user_id=user_id,
                mode="voice",
                timeout=25.0,
            )

        async for ev in token_stream:
            if not coordinator.is_turn_valid(turn_id):
                logger.info("🛑 [Turn %d] Bị ngắt trong lúc nhận stream từ LLM.", turn_id)
                break

            ev_type = ev.get("type")
            if ev_type == "init":
                new_conv_id = ev.get("conversation_id")
                coordinator.update_conversation_id(new_conv_id)
                if room:
                    raw_emotion = ev.get("emotion")
                    if not raw_emotion and personality_engine:
                        tone = personality_engine.get_tone()
                        if tone == CompanionTone.PLAYFUL_WITTY:
                            raw_emotion = "playful"
                        elif tone == CompanionTone.CLEAR_SERIOUS:
                            raw_emotion = "calm"
                        elif tone == CompanionTone.GENTLE_EMPATHETIC:
                            raw_emotion = "empathetic"
                        elif tone == CompanionTone.STORYTELLING:
                            raw_emotion = "storytelling"
                        else:
                            raw_emotion = "happy"

                    if emotion_mgr and emotion_pub:
                        em_ev = emotion_mgr.process_turn(
                            turn_id=turn_id,
                            user_text=question,
                            dialogue_state=ev.get("dialogue_state"),
                            raw_llm_emotion=raw_emotion,
                            recent_turns=memory_mgr.recent_turns if memory_mgr else None,
                            active_topic=memory_mgr.active_topic if memory_mgr else None,
                        )
                        await emotion_pub.publish(room, em_ev, dialogue_state=ev.get("dialogue_state"))
                    else:
                        await send_room_data(room, {
                            "type": "emotion",
                            "emotion": raw_emotion or "happy",
                            "speaking_style": ev.get("speaking_style", "warm_friendly"),
                            "dialogue_state": ev.get("dialogue_state"),
                        })

            elif ev_type == "token":
                if not first_chunk_recorded:
                    first_chunk_recorded = True
                    coordinator.record_llm_first_chunk(turn_id)

                # If wait_sentence was already spoken for a trip creation command, suppress redundant LLM speech
                if is_planning:
                    continue

                token = ev.get("token", "")
                buffer += token

                if sentence_idx == 0:
                    # 1. First chunk: balance fast Time-to-First-Audio (TTFA) with natural prosody
                    parts = sentence_delimiters.split(buffer)
                    if len(parts) > 1:
                        sentence = (parts[0] + parts[1]).strip()
                        buffer = "".join(parts[2:])
                        if sentence:
                            await emit_and_enqueue_sentence(sentence)
                    else:
                        clause_parts = clause_delimiters.split(buffer)
                        if len(clause_parts) > 1 and len((clause_parts[0] + clause_parts[1]).split()) >= 3:
                            sentence = (clause_parts[0] + clause_parts[1]).strip()
                            buffer = "".join(clause_parts[2:])
                            if sentence:
                                await emit_and_enqueue_sentence(sentence)
                        elif buffer.endswith((" ", "\t")) and len(buffer.split()) >= early_first_chunk_words:
                            words = buffer.split()
                            sentence = " ".join(words[:early_first_chunk_words]).strip()
                            buffer = " ".join(words[early_first_chunk_words:]) + " "
                            if sentence:
                                await emit_and_enqueue_sentence(sentence)
                else:
                    # 2. Subsequent chunks: group by full grammatical sentences or long clauses (>= 9 words)
                    parts = sentence_delimiters.split(buffer)
                    if len(parts) > 1:
                        sentence = (parts[0] + parts[1]).strip()
                        buffer = "".join(parts[2:])
                        if sentence:
                            await emit_and_enqueue_sentence(sentence)
                    else:
                        clause_parts = clause_delimiters.split(buffer)
                        if len(clause_parts) > 1 and len((clause_parts[0] + clause_parts[1]).split()) >= 9:
                            sentence = (clause_parts[0] + clause_parts[1]).strip()
                            buffer = "".join(clause_parts[2:])
                            if sentence:
                                await emit_and_enqueue_sentence(sentence)
                        elif buffer.endswith((" ", "\t")) and len(buffer.split()) >= subsequent_chunk_words:
                            words = buffer.split()
                            sentence = " ".join(words[:subsequent_chunk_words]).strip()
                            buffer = " ".join(words[subsequent_chunk_words:]) + " "
                            if sentence:
                                await emit_and_enqueue_sentence(sentence)

            elif ev_type == "done":
                coordinator.record_llm_completed(turn_id)
                new_conv_id = ev.get("conversation_id")
                coordinator.update_conversation_id(new_conv_id)
                if room:
                    await send_room_data(room, {
                        "type": "conversation",
                        "conversation_id": new_conv_id,
                    })
                    await send_room_data(room, {
                        "type": "metadata",
                        "conversation_id": new_conv_id,
                        "planning_context": ev.get("planning_context"),
                        "planning_status": ev.get("planning_status"),
                        "is_ready_to_generate": ev.get("is_ready_to_generate"),
                        "planning_action": ev.get("planning_action"),
                        "media": ev.get("media", []),
                        "emotion": ev.get("emotion"),
                        "speaking_style": ev.get("speaking_style"),
                        "dialogue_state": ev.get("dialogue_state"),
                    })

            elif ev_type == "error":
                logger.error("Lỗi từ RAG stream event: %s", ev.get("message"))
                stream_failed = True
                if room:
                    await send_room_data(room, {
                        "type": "error",
                        "message": "Không thể kết nối dịch vụ AI. Vui lòng thử lại.",
                    })
                break

        # Push any remaining sentence in buffer
        remaining = buffer.strip()
        if remaining and not is_planning and coordinator.is_turn_valid(turn_id):
            await emit_and_enqueue_sentence(remaining)

    except asyncio.CancelledError:
        logger.debug("Luồng stream RAG lượt %d bị hủy.", turn_id)
    except Exception as exc:
        logger.error("❌ Lỗi trong stream RAG lượt %d: %s. Thử gọi API fallback.", turn_id, exc)
        if coordinator.is_turn_valid(turn_id) and not first_chunk_recorded:
            try:
                rag_result = await rag_client.ask(
                    question=question,
                    conversation_id=coordinator.conversation_id,
                    user_id=user_id,
                    mode="voice",
                )
                coordinator.record_llm_first_chunk(turn_id)
                answer_text = rag_result.get("answer", "")
                coordinator.update_conversation_id(rag_result.get("conversation_id"))
                if answer_text:
                    await emit_and_enqueue_sentence(answer_text)
            except Exception as fb_err:
                logger.error("❌ Lỗi cả fallback RAG: %s", fb_err)
    finally:
        # Signal queue termination and wait for audio completion
        try:
            await sentence_queue.put(None)
            await tts_task
        except Exception:
            pass

        try:
            if coordinator.is_turn_valid(turn_id) and not stream_failed:
                full_answer = " ".join(full_answer_parts).strip()
                coordinator.record_tts_complete(turn_id, full_answer)
                if memory_mgr is not None and full_answer:
                    memory_mgr.add_assistant_turn(turn_id, full_answer)

                # Publish final complete transcript and ready state to room
                if room:
                    await send_room_data(room, {
                        "type": "transcript",
                        "role": "assistant",
                        "text": full_answer,
                        "is_final": True,
                    })
            else:
                coordinator.is_agent_thinking = False
                coordinator.is_agent_speaking = False
        finally:
            # Unconditionally reset agent busy state and notify frontend that listening is active
            coordinator.is_agent_thinking = False
            coordinator.is_agent_speaking = False
            if silence_mgr is not None:
                silence_mgr.on_agent_speech_completed()
            if room:
                await send_room_data(room, {
                    "type": "state",
                    "state": "ready",
                    "text": None,
                })


async def process_user_audio_with_rag(
    track: rtc.Track,
    participant: rtc.RemoteParticipant,
    room: rtc.Room,
    blaze_stt: BlazeSTT,
    blaze_tts: BlazeTTS,
    rag_client: TravelWiseRAGClient,
    audio_source: rtc.AudioSource,
    initial_conversation_id: Optional[int],
    user_id: Optional[int],
    coordinator: Optional[ConversationCoordinator] = None,
    personality_engine: Optional[PersonalityEngine] = None,
    proactive_mgr: Optional[ProactiveDialogueManager] = None,
    silence_mgr: Optional[AdaptiveSilenceManager] = None,
    memory_mgr: Optional[SessionMemoryManager] = None,
    quiz_mgr: Optional[QuizManager] = None,
    emotion_mgr: Optional[EmotionManager] = None,
    emotion_pub: Optional[EmotionPublisher] = None,
) -> None:
    """End-to-end voice loop with real-time VAD interruption, turn coordination, and streaming sentence TTS."""
    logger.info(
        "🎙️ Bắt đầu luồng hội thoại giọng nói cho người dùng: %s (conv_id=%s, user_id=%s)",
        participant.identity,
        initial_conversation_id,
        user_id,
    )

    if coordinator is None:
        coordinator = ConversationCoordinator(
            conversation_id=initial_conversation_id,
            user_id=user_id,
        )
    else:
        coordinator.update_conversation_id(initial_conversation_id)
        if user_id is not None:
            coordinator.user_id = user_id

    if memory_mgr is None:
        memory_mgr = SessionMemoryManager()
    if personality_engine is None:
        personality_engine = PersonalityEngine(PersonalityConfig(speaker_id=blaze_tts.speaker_id))
    if quiz_mgr is None:
        quiz_mgr = QuizManager(persona_name=personality_engine.persona_name)
    if proactive_mgr is None:
        proactive_mgr = ProactiveDialogueManager(
            persona_name=personality_engine.persona_name,
            memory_manager=memory_mgr,
            quiz_manager=quiz_mgr,
        )
    else:
        if proactive_mgr.memory_manager is None:
            proactive_mgr.memory_manager = memory_mgr
        if proactive_mgr.quiz_manager is None:
            proactive_mgr.quiz_manager = quiz_mgr
    if silence_mgr is None:
        silence_mgr = AdaptiveSilenceManager(
            silence_threshold_seconds=10.0,
            cooldown_seconds=35.0,
            max_consecutive_nudges=2,
        )
    if emotion_mgr is None:
        emotion_mgr = EmotionManager()
    if emotion_pub is None:
        emotion_pub = EmotionPublisher(send_room_data)
    event_loop = asyncio.get_running_loop()
    control_tasks: set[asyncio.Task] = set()
    last_ai_spoken_text: str = ""
    last_ai_speech_end_ts: float = 0.0
    last_submitted_turn_norm: str = ""
    last_submitted_turn_ts: float = 0.0
    last_submitted_quiz_qid: Optional[str] = None

    def schedule_control_task(coro) -> None:
        if event_loop.is_closed():
            coro.close()
            return
        task = event_loop.create_task(coro)
        control_tasks.add(task)
        task.add_done_callback(control_tasks.discard)

    def interrupt_agent_audio(reason: str) -> None:
        nonlocal last_ai_speech_end_ts
        coordinator.handle_interruption(reason=reason)
        audio_source.clear_queue()
        last_ai_speech_end_ts = time.perf_counter()
        if emotion_mgr is not None:
            em_ev = emotion_mgr.on_interruption(coordinator.current_turn_id)
            if emotion_pub is not None:
                schedule_control_task(emotion_pub.publish(room, em_ev))

    def _get_active_destination() -> Optional[str]:
        if memory_mgr and memory_mgr.entities.destinations:
            return memory_mgr.entities.destinations[-1]
        return None

    async def _publish_quiz_event(q_ev: Any) -> None:
        await send_room_data(room, q_ev.to_payload())
        if getattr(q_ev, "event", None) == QuizEventType.QUIZ_STATE:
            await send_room_data(room, {
                "type": "quiz_state",
                **q_ev.data,
            })

    async def _execute_quiz_turn(
        quiz_out: QuizTurnOutput,
        turn_id: int,
        user_transcript: Optional[str] = None,
    ) -> None:
        """Publish quiz events, synchronize emotion, and speak ONLY the intended quiz turn."""
        nonlocal last_ai_spoken_text, last_ai_speech_end_ts, latest_user_text
        try:
            if user_transcript:
                await send_room_data(room, {
                    "type": "transcript",
                    "role": "user",
                    "text": user_transcript,
                    "is_final": True,
                })

            em_ev = emotion_mgr.set_explicit_emotion(
                turn_id=turn_id,
                primary=quiz_out.emotion,
                secondary=EmotionState.HAPPY,
                intensity=0.85,
            )
            await emotion_pub.publish(room, em_ev)

            for q_ev in quiz_out.events:
                q_ev.turn_id = turn_id
                await _publish_quiz_event(q_ev)

            completed = True
            if quiz_out.spoken_text:
                last_ai_spoken_text = quiz_out.spoken_text
                latest_user_text = ""
                await send_room_data(room, {
                    "type": "transcript",
                    "role": "assistant",
                    "text": quiz_out.spoken_text,
                    "is_final": True,
                })
                if config.BLAZE_API_KEY:
                    silence_mgr.on_agent_speech_started()
                    completed = await speak_sentence(
                        sentence=quiz_out.spoken_text,
                        blaze_tts=blaze_tts,
                        audio_source=audio_source,
                        coordinator=coordinator,
                        turn_id=turn_id,
                        room=room,
                    )
                    last_ai_speech_end_ts = time.perf_counter()
                    latest_user_text = ""
                    if completed and coordinator.is_turn_valid(turn_id):
                        coordinator.record_tts_complete(turn_id, quiz_out.spoken_text)
                        memory_mgr.add_assistant_turn(turn_id, quiz_out.spoken_text)
                else:
                    coordinator.record_tts_complete(turn_id, quiz_out.spoken_text)
                    memory_mgr.add_assistant_turn(turn_id, quiz_out.spoken_text)
                    last_ai_speech_end_ts = time.perf_counter()

            if not (completed and coordinator.is_turn_valid(turn_id)):
                return

            # Strict post-TTS state transitions (never auto-answer after asking a question)
            if quiz_out.is_question_turn or quiz_out.requires_clarification or quiz_out.is_silence_nudge:
                wait_ev = quiz_mgr.on_question_tts_completed(turn_id=turn_id)
                if wait_ev is not None:
                    await _publish_quiz_event(wait_ev)
                return

            if quiz_out.is_feedback_turn:
                if quiz_out.has_next_question:
                    # Brief pause before asking next question so user can digest or barge in
                    await asyncio.sleep(0.55)
                    if not coordinator.is_turn_valid(turn_id) or not quiz_mgr.is_quiz_active:
                        return
                next_out = quiz_mgr.advance_after_feedback(turn_id=turn_id, wait_for_tts=True)
                if next_out.handled and coordinator.is_turn_valid(turn_id):
                    await _execute_quiz_turn(quiz_out=next_out, turn_id=turn_id)
                return
        except asyncio.CancelledError:
            logger.debug("Quiz turn %d cancelled (barge-in or shutdown).", turn_id)
        finally:
            coordinator.is_agent_thinking = False
            coordinator.is_agent_speaking = False
            silence_mgr.on_agent_speech_completed()
            await send_room_data(room, {
                "type": "state",
                "state": "ready",
                "text": None,
            })

    @room.on("data_received")
    def on_control_data(*args) -> None:
        if not args:
            return
        packet = args[0]
        raw_data = getattr(packet, "data", packet)
        if not isinstance(raw_data, bytes):
            return
        try:
            payload = json.loads(raw_data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if isinstance(payload, dict):
            cmd = payload.get("command") or payload.get("type")
            if (
                (payload.get("type") == "command" and payload.get("command") == "stop_speaking")
                or payload.get("type") == "interrupt"
            ):
                logger.info("🛑 Nhận lệnh dừng đọc vật lý/ngắt voice từ %s.", participant.identity)
                interrupt_agent_audio("Physical stop or interrupt")
                schedule_control_task(
                    send_room_data(room, {"type": "state", "state": "ready"})
                )
            elif cmd in ("pause", "quiet", "mute"):
                logger.info("⏸️ Nhận lệnh tạm dừng chủ động từ %s.", participant.identity)
                silence_mgr.set_paused(True)
            elif cmd in ("resume", "unmute"):
                logger.info("▶️ Nhận lệnh tiếp tục chủ động từ %s.", participant.identity)
                silence_mgr.set_paused(False)
            elif payload.get("type") == "quiz_command" or cmd in (
                "start_quiz",
                "resume_quiz",
                "accept_quiz",
                "reject_quiz",
                "answer_quiz",
                "request_hint",
                "skip_question",
                "next_question",
                "end_quiz",
                "cancel_quiz",
                "exit_quiz",
            ):
                logger.info("🎮 [Quiz Command Received] Nhận lệnh Quiz từ UI (%s): %s", participant.identity, payload)
                interrupt_agent_audio("User interacted with Quiz UI")
                silence_mgr.on_user_speech_detected()
                next_turn_id = coordinator.current_turn_id + 1
                quiz_out = quiz_mgr.handle_data_command(
                    payload=payload,
                    turn_id=next_turn_id,
                    active_destination=_get_active_destination(),
                    wait_for_tts=True,
                    auto_advance=False,
                )
                if quiz_out.handled:
                    t_id = coordinator.start_new_turn(question=f"[quiz_cmd:{cmd}]")
                    coordinator.record_stt_done(t_id, f"[quiz_cmd:{cmd}]")
                    q_task = asyncio.create_task(
                        _execute_quiz_turn(quiz_out=quiz_out, turn_id=t_id),
                        name=f"Turn-{t_id}.QuizCmd",
                    )
                    coordinator.register_task(q_task)

    coordinator.record_microphone_capture_started()
    audio_stream = rtc.AudioStream(track)
    stt_stream = blaze_stt.stream()

    # Optimized VAD parameters: 100ms speech window prevents accidental clicks/breath triggers
    # 200ms silence window paired with Context-Aware Adaptive Endpointing allows instant turn handoff
    vad_model = silero.VAD.load(
        min_speech_duration=0.10,
        min_silence_duration=0.20,
        activation_threshold=0.55,
    )
    vad_stream = vad_model.stream()

    latest_user_text: str = ""
    active_turn_text: str = ""
    last_vad_speech_end_ts: Optional[float] = None
    active_preemptive: Optional[PreemptiveRAGSession] = None
    preemptive_debounce_task: Optional[asyncio.Task] = None
    pending_vad_task: Optional[asyncio.Task] = None
    turn_lock = asyncio.Lock()

    def _clear_active_turn() -> None:
        nonlocal active_turn_text
        active_turn_text = ""

    def _normalize_text(t: str) -> str:
        return re.sub(r"[?!.,;:—–\s]+", "", t.lower())

    def _is_echo_or_noise(text: str) -> bool:
        """Prevent AI-generated audio from looping back through mic STT as user answer."""
        if not text or not text.strip():
            return True
        now_ts = time.perf_counter()
        if coordinator.is_agent_speaking or (now_ts - last_ai_speech_end_ts) < 0.85:
            ai_ref = last_ai_spoken_text
            if coordinator._current_metrics and coordinator._current_metrics.answer_text:
                ai_ref = f"{ai_ref} {coordinator._current_metrics.answer_text}".strip()
            if AnswerEvaluator.is_probable_echo(text, ai_ref):
                logger.info("🔇 [Anti-Echo] Bỏ qua âm thanh phản hồi của chính AI: '%s'", text)
                return True
        return False

    async def _prewarm_connections() -> None:
        """Pre-warm HTTP pool to FastAPI and persistent WebSocket to Blaze TTS."""
        try:
            rag_client.get_client()
            if config.BLAZE_API_KEY:
                await blaze_tts.get_or_connect_ws()
        except Exception as exc:
            logger.debug("Pre-warm connection skipped: %s", exc)

    def _cancel_active_preemptive(reason: str = "Transcript changed") -> None:
        nonlocal active_preemptive, preemptive_debounce_task
        if preemptive_debounce_task and not preemptive_debounce_task.done():
            preemptive_debounce_task.cancel()
        preemptive_debounce_task = None
        if active_preemptive is not None:
            active_preemptive.cancel()
            active_preemptive = None
            coordinator.cancel_preemptive_tasks(reason=reason)

    def _schedule_preemptive_generation(candidate_text: str) -> None:
        """Speculatively start RAG generation when partial transcript has >= 4 words and stays stable for 90ms."""
        nonlocal preemptive_debounce_task, active_preemptive
        clean_cand = candidate_text.strip()
        words = clean_cand.split()
        if len(words) < 4:
            return
        lower_cand = re.sub(r"[?!.,;:—–]+$", "", clean_cand.lower()).strip()
        last_word = lower_cand.split()[-1] if lower_cand.split() else ""
        if last_word in _HESITATION_SUFFIXES:
            return

        norm_cand = _normalize_text(clean_cand)
        if active_preemptive is not None and active_preemptive.normalized_question == norm_cand:
            return

        if preemptive_debounce_task and not preemptive_debounce_task.done():
            preemptive_debounce_task.cancel()

        async def _delayed_preemptive():
            nonlocal active_preemptive
            try:
                await asyncio.sleep(0.09)
                if coordinator.is_busy:
                    return
                if _normalize_text(latest_user_text) != norm_cand:
                    return
                if active_preemptive is not None:
                    if active_preemptive.normalized_question == norm_cand:
                        return
                    active_preemptive.cancel()
                logger.info("🔮 [Preemptive RAG Start] Khởi chạy dự đoán sớm cho partial: '%s'", clean_cand)
                session = PreemptiveRAGSession(
                    question=clean_cand,
                    normalized_question=norm_cand,
                    rag_client=rag_client,
                    conversation_id=coordinator.conversation_id,
                    user_id=coordinator.user_id,
                )
                active_preemptive = session
                session.start(coordinator)
            except asyncio.CancelledError:
                pass

        preemptive_debounce_task = asyncio.create_task(_delayed_preemptive(), name="Preemptive.Debounce")

    async def trigger_turn(
        question_text: str,
        source: str = "stt_final",
        stt_confidence: float = 1.0,
    ) -> None:
        nonlocal active_turn_text, latest_user_text, last_vad_speech_end_ts, active_preemptive
        nonlocal last_submitted_turn_norm, last_submitted_turn_ts, last_submitted_quiz_qid
        clean_text = question_text.strip()
        if not clean_text or _is_echo_or_noise(clean_text):
            return

        async with turn_lock:
            norm_clean = _normalize_text(clean_text)
            norm_active = _normalize_text(active_turn_text)
            now_ts = time.perf_counter()
            cur_qid = (
                quiz_mgr.session.current_question.id
                if (quiz_mgr.is_quiz_active and quiz_mgr.session.current_question)
                else None
            )

            if norm_clean == norm_active and coordinator.is_busy:
                logger.debug("⏭️ [Turn Trigger Skip] Bỏ qua câu trùng lặp đang xử lý: '%s' (source=%s)", clean_text, source)
                return

            # Deduplicate VAD_ENDPOINT vs STT_FINAL double triggers for the same utterance/question
            if last_submitted_turn_norm and (now_ts - last_submitted_turn_ts) < 2.5:
                if cur_qid == last_submitted_quiz_qid and (
                    norm_clean == last_submitted_turn_norm
                    or norm_clean in last_submitted_turn_norm
                    or last_submitted_turn_norm in norm_clean
                ):
                    logger.info("⏭️ [Turn Dedup] Bỏ qua trigger trùng lặp (%s) cho câu hỏi %s: '%s'", source, cur_qid, clean_text)
                    return

            active_turn_text = clean_text
            latest_user_text = ""
            last_submitted_turn_norm = norm_clean
            last_submitted_turn_ts = now_ts
            last_submitted_quiz_qid = cur_qid

            # Check if we have a matching PreemptiveRAGSession
            matched_preemptive: Optional[PreemptiveRAGSession] = None
            if active_preemptive is not None and not active_preemptive.cancelled:
                if active_preemptive.normalized_question == norm_clean:
                    matched_preemptive = active_preemptive
                    active_preemptive = None
                    logger.info("🎯 [Preemptive RAG HIT] Tái sử dụng stream dự đoán sớm cho: '%s'", clean_text)
                else:
                    _cancel_active_preemptive("Final transcript diverged from partial")

            logger.info("⚡ [Turn Triggered via %s] %s: '%s' (preemptive_hit=%s)", source, participant.identity, clean_text, matched_preemptive is not None)

            # Record user activity for adaptive silence and session memory
            memory_mgr.add_user_turn(turn_id=coordinator.current_turn_id + 1, text=clean_text)
            silence_mgr.on_user_speech_detected()
            proactive_mgr.update_topic_from_text(clean_text)

            # Resolve contextual cues (e.g. "ở đó có gì vui?", "giá vé bao nhiêu?") using working memory
            contextual_query = memory_mgr.resolve_contextual_query(clean_text)

            # Fast-path for conversational pause / silence request ("chờ tí", "khoan đã", "im lặng nào")
            tone, humor_allowed, hint = personality_engine.evaluate_context(clean_text)
            if hint == "pause_acknowledged":
                silence_mgr.set_paused(True)
                turn_id = coordinator.start_new_turn(question=clean_text)
                coordinator.record_stt_done(turn_id, clean_text)
                pause_reply = personality_engine.get_quick_pause_response()
                memory_mgr.add_assistant_turn(turn_id, pause_reply)
                logger.info("⏸️ [Companion Pause] Người dùng yêu cầu tạm dừng, phản hồi hóm hỉnh: '%s'", pause_reply)
                pause_em_ev = emotion_mgr.set_explicit_emotion(
                    turn_id=turn_id,
                    primary=EmotionState.CALM,
                    secondary=EmotionState.HAPPY,
                    intensity=0.65,
                )
                await emotion_pub.publish(room, pause_em_ev)
                await send_room_data(room, {
                    "type": "transcript",
                    "role": "assistant",
                    "text": pause_reply,
                    "is_final": True,
                })
                if config.BLAZE_API_KEY:
                    silence_mgr.on_agent_speech_started()
                    completed = await speak_sentence(
                        sentence=pause_reply,
                        blaze_tts=blaze_tts,
                        audio_source=audio_source,
                        coordinator=coordinator,
                        turn_id=turn_id,
                        room=room,
                    )
                    if completed and coordinator.is_turn_valid(turn_id):
                        coordinator.record_tts_complete(turn_id, pause_reply)
                silence_mgr.on_agent_speech_completed()
                await send_room_data(room, {
                    "type": "state",
                    "state": "ready",
                    "text": None,
                })
                _clear_active_turn()
                return

            # Interactive Quiz & Play Engine check (8-state voice quiz + Gemini semantic evaluation)
            if quiz_mgr.is_quiz_active or tone != CompanionTone.CLEAR_SERIOUS:
                cmd = AnswerEvaluator.detect_quiz_command(clean_text, quiz_mgr.session.state)
                if cmd is not None:
                    quiz_out = quiz_mgr.handle_user_utterance(
                        user_text=clean_text,
                        turn_id=coordinator.current_turn_id + 1,
                        active_destination=_get_active_destination(),
                        stt_confidence=stt_confidence,
                        wait_for_tts=True,
                        auto_advance=False,
                    )
                elif quiz_mgr.is_quiz_active and quiz_mgr.session.state in (
                    QuizSessionState.ASKING,
                    QuizSessionState.WAITING_FOR_ANSWER,
                ):
                    low = clean_text.lower()
                    if any(w in low for w in ["tạo lịch trình", "lên lịch trình", "lập lịch trình"]):
                        quiz_mgr.session.state = QuizSessionState.CANCELLED
                        idle_ev = quiz_mgr.transition_conversation_state(
                            QuizConversationState.IDLE,
                            reason="pivoted_to_trip_planning",
                            turn_id=coordinator.current_turn_id + 1,
                            emotion="happy",
                        )
                        await _publish_quiz_event(idle_ev)
                        quiz_out = QuizTurnOutput(handled=False)
                    else:
                        quiz_out = await quiz_mgr.evaluate_and_submit_answer_async(
                            user_answer=clean_text,
                            turn_id=coordinator.current_turn_id + 1,
                            stt_confidence=stt_confidence,
                            rag_client=rag_client,
                            auto_advance=False,
                            wait_for_tts=True,
                            on_state_event=_publish_quiz_event,
                        )
                else:
                    quiz_out = QuizTurnOutput(handled=False)

                if quiz_out.handled:
                    if matched_preemptive is not None:
                        matched_preemptive.cancel()
                    _cancel_active_preemptive("Handled by Quiz Engine")
                    turn_id = coordinator.start_new_turn(question=clean_text)
                    if last_vad_speech_end_ts is not None:
                        coordinator.record_user_speech_end(turn_id, timestamp=last_vad_speech_end_ts)
                        last_vad_speech_end_ts = None
                    coordinator.record_stt_done(turn_id, clean_text)
                    logger.info("🎮 [Quiz Engine Turn %d] Xử lý tương tác Quiz cho: '%s'", turn_id, clean_text)
                    q_task = asyncio.create_task(
                        _execute_quiz_turn(
                            quiz_out=quiz_out,
                            turn_id=turn_id,
                            user_transcript=clean_text,
                        ),
                        name=f"Turn-{turn_id}.QuizVoice",
                    )
                    q_task.add_done_callback(lambda _: _clear_active_turn())
                    coordinator.register_task(q_task)
                    return

                # Never leak active quiz utterance to generic RAG if quiz is mid-evaluation/responding
                if quiz_mgr.is_quiz_active and quiz_mgr.conversation_state in (
                    QuizConversationState.PROCESSING_ANSWER,
                    QuizConversationState.AI_RESPONDING,
                    QuizConversationState.QUESTION_COMPLETED,
                ):
                    _clear_active_turn()
                    return

            # Publish final user transcript to frontend room for live caption display
            await send_room_data(room, {
                "type": "transcript",
                "role": "user",
                "text": clean_text,
                "is_final": True,
            })

            # Start new conversational turn and record VAD + STT timing accurately
            turn_id = coordinator.start_new_turn(
                question=clean_text,
                preemptive_hit=(matched_preemptive is not None),
            )
            if last_vad_speech_end_ts is not None:
                coordinator.record_user_speech_end(turn_id, timestamp=last_vad_speech_end_ts)
                last_vad_speech_end_ts = None
            coordinator.record_stt_done(turn_id, clean_text)

            # Launch streaming RAG + sentence TTS as a cancellable task
            turn_task = asyncio.create_task(
                stream_and_speak_rag_response(
                    question=contextual_query,
                    turn_id=turn_id,
                    coordinator=coordinator,
                    rag_client=rag_client,
                    blaze_tts=blaze_tts,
                    audio_source=audio_source,
                    room=room,
                    user_id=coordinator.user_id,
                    preemptive_session=matched_preemptive,
                    personality_engine=personality_engine,
                    silence_mgr=silence_mgr,
                    memory_mgr=memory_mgr,
                    emotion_mgr=emotion_mgr,
                    emotion_pub=emotion_pub,
                ),
                name=f"Turn-{turn_id}.Response",
            )
            turn_task.add_done_callback(lambda _: _clear_active_turn())
            coordinator.register_task(turn_task)

    async def forward_audio_to_stt_and_vad() -> None:
        """Push WebRTC audio frames simultaneously into Blaze STT and Silero VAD."""
        try:
            async for event in audio_stream:
                stt_stream.push_frame(event.frame)
                vad_stream.push_frame(event.frame)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Lỗi khi chuyển tiếp audio sang STT/VAD: %s", e)
        finally:
            stt_stream.end_input()
            vad_stream.end_input()

    async def monitor_vad_interruption() -> None:
        """Monitor Silero VAD events for end-of-speech and instant user interruptions."""
        nonlocal last_vad_speech_end_ts, pending_vad_task
        try:
            async for vad_event in vad_stream:
                if vad_event.type == vad.VADEventType.START_OF_SPEECH:
                    coordinator.record_user_speech_started()
                    silence_mgr.on_user_speech_detected()
                    if pending_vad_task and not pending_vad_task.done():
                        pending_vad_task.cancel()
                        pending_vad_task = None
                    # Pre-warm TTS & HTTP connections while user is speaking so they are hot on END_OF_SPEECH
                    schedule_control_task(_prewarm_connections())
                    # Interrupt immediately when user begins speaking while agent is busy
                    probability = getattr(vad_event, "probability", 1.0)
                    interrupt_threshold = 0.70 if coordinator.is_agent_speaking else 0.55
                    if coordinator.is_busy and probability >= interrupt_threshold:
                        logger.info(
                            "🛑 [VAD Interruption Detected] Phát hiện tiếng nói người dùng khi Agent đang bận (prob=%.2f)!",
                            probability,
                        )
                        interrupt_agent_audio(
                            f"User started speaking (prob={probability:.2f})"
                        )
                        # Notify frontend that AI was interrupted and is listening again
                        await send_room_data(room, {"type": "state", "state": "ready"})

                    if quiz_mgr.is_quiz_active and not coordinator.is_busy:
                        sp_ev = quiz_mgr.on_user_speech_started(turn_id=coordinator.current_turn_id + 1)
                        if sp_ev is not None:
                            await _publish_quiz_event(sp_ev)

                elif vad_event.type == vad.VADEventType.END_OF_SPEECH:
                    # User stopped speaking. Record timestamp for latency tracking
                    last_vad_speech_end_ts = time.perf_counter()
                    coordinator.record_user_speech_end(coordinator.current_turn_id, timestamp=last_vad_speech_end_ts)

                    # Context-Aware Adaptive Endpointing Debounce:
                    # In active quiz, wait slightly longer so Blaze STT FINAL_TRANSCRIPT handles evaluation cleanly
                    debounce_delay = compute_adaptive_endpoint_delay(latest_user_text)
                    if quiz_mgr.is_quiz_active:
                        debounce_delay = max(debounce_delay, 0.75)

                    if pending_vad_task and not pending_vad_task.done():
                        pending_vad_task.cancel()

                    async def delayed_vad_turn(delay: float):
                        await asyncio.sleep(delay)
                        coordinator.record_vad_endpoint_detected()
                        if latest_user_text.strip() and not coordinator.is_busy:
                            await trigger_turn(latest_user_text, source="vad_endpoint")

                    pending_vad_task = asyncio.create_task(delayed_vad_turn(debounce_delay), name="VAD.EndpointDebounce")
                    coordinator.register_task(pending_vad_task)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Lỗi trong luồng giám sát VAD: %s", e)

    async def consume_stt_and_query_rag() -> None:
        """Receive transcripts from Blaze STT, query streaming Gemini/RAG, and respond via Blaze TTS."""
        nonlocal latest_user_text, pending_vad_task
        try:
            async for speech_event in stt_stream:
                if speech_event.type == stt.SpeechEventType.INTERIM_TRANSCRIPT:
                    transcript = speech_event.alternatives[0].text
                    logger.debug("⏳ [Blaze STT Interim] %s: %s", participant.identity, transcript)
                    if transcript.strip() and not _is_echo_or_noise(transcript):
                        coordinator.record_stt_partial()
                        new_clean = transcript.strip()
                        # If user continued speaking and changed the transcript, cancel pending endpoint & stale preemptive task
                        if _normalize_text(new_clean) != _normalize_text(latest_user_text):
                            if pending_vad_task and not pending_vad_task.done():
                                pending_vad_task.cancel()
                                pending_vad_task = None
                            if active_preemptive is not None and active_preemptive.normalized_question != _normalize_text(new_clean):
                                _cancel_active_preemptive("Partial transcript updated")
                        latest_user_text = new_clean
                        if not quiz_mgr.is_quiz_active:
                            if len(latest_user_text.split()) >= 3:
                                rag_client.get_client()
                            resolved_cand = memory_mgr.resolve_contextual_query(latest_user_text)
                            _schedule_preemptive_generation(resolved_cand)
                        await send_room_data(room, {
                            "type": "transcript",
                            "role": "user",
                            "text": transcript,
                            "is_final": False,
                        })

                elif speech_event.type == stt.SpeechEventType.FINAL_TRANSCRIPT:
                    alt = speech_event.alternatives[0]
                    transcript = alt.text.strip()
                    if not transcript or _is_echo_or_noise(transcript):
                        continue

                    raw_conf = getattr(alt, "confidence", None)
                    stt_confidence = float(raw_conf) if isinstance(raw_conf, (int, float)) else 1.0

                    if pending_vad_task and not pending_vad_task.done():
                        pending_vad_task.cancel()
                        pending_vad_task = None
                    coordinator.record_vad_endpoint_detected()
                    logger.info(
                        "🗣️ [Blaze STT Final] %s: '%s' (conf=%.2f)",
                        participant.identity,
                        transcript,
                        stt_confidence,
                    )
                    latest_user_text = transcript
                    await trigger_turn(
                        transcript,
                        source="stt_final",
                        stt_confidence=stt_confidence,
                    )

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Lỗi trong luồng xử lý STT: %s", e)
            await send_room_data(room, {
                "type": "state",
                "state": "error",
                "error": "Kết nối nhận diện giọng nói bị gián đoạn. Vui lòng thử kết nối lại.",
            })

    async def monitor_adaptive_silence() -> None:
        """Periodic background monitoring to proactively initiate conversation during silence."""
        try:
            while True:
                await asyncio.sleep(1.0)
                if coordinator.is_busy or coordinator.is_agent_speaking or coordinator.is_agent_thinking:
                    continue

                # During active quiz: run progressive quiz silence rules (never reveal answer, never nudge unrelated topics)
                if quiz_mgr.is_quiz_active:
                    quiz_silence_out = quiz_mgr.check_quiz_silence(
                        turn_id=coordinator.current_turn_id + 1,
                    )
                    if quiz_silence_out is not None and quiz_silence_out.handled:
                        logger.info("🤫 [Quiz Silence Nudge] Nhắc nhẹ hoặc gợi ý cho người dùng...")
                        t_id = coordinator.start_new_turn(question="[quiz_silence_reminder]")
                        coordinator.record_stt_done(t_id, "[quiz_silence_reminder]")
                        await _execute_quiz_turn(quiz_out=quiz_silence_out, turn_id=t_id)
                    continue

                if not silence_mgr.should_trigger_nudge():
                    continue

                # Check if we can proactively invite the user to play a fun travel quiz
                quiz_invite = None
                if len(memory_mgr.recent_turns) >= 1 or proactive_mgr.last_topic is not None:
                    quiz_invite = proactive_mgr.maybe_generate_quiz_invitation(
                        turn_id=coordinator.current_turn_id + 1,
                        is_paused=silence_mgr.is_paused,
                        is_planning_active=(proactive_mgr.last_topic == "planning"),
                        is_serious_context=False,
                    )

                if quiz_invite is not None and quiz_invite.handled:
                    silence_mgr.record_nudge_triggered()
                    logger.info("🎮 [Proactive Quiz Invitation] Mời người dùng chơi đố vui: '%s'", quiz_invite.spoken_text)
                    turn_id = coordinator.start_new_turn(question="[proactive_quiz_invitation]")
                    coordinator.record_stt_done(turn_id, "[proactive_quiz_invitation]")
                    await _execute_quiz_turn(quiz_out=quiz_invite, turn_id=turn_id)
                    continue

                nudge_text = proactive_mgr.generate_follow_up()
                if not nudge_text:
                    continue

                silence_mgr.record_nudge_triggered()
                silence_mgr.on_agent_speech_started()
                logger.info("✨ [Proactive Companion Nudge] Kích hoạt câu gợi mở sau khoảng lặng: '%s'", nudge_text)

                turn_id = coordinator.start_new_turn(question="[proactive_silence_nudge]")
                coordinator.record_stt_done(turn_id, "[proactive_silence_nudge]")

                nudge_em_ev = emotion_mgr.set_explicit_emotion(
                    turn_id=turn_id,
                    primary=EmotionState.CURIOUS,
                    secondary=EmotionState.PLAYFUL,
                    intensity=0.78,
                )
                await emotion_pub.publish(room, nudge_em_ev)
                await send_room_data(room, {
                    "type": "transcript",
                    "role": "assistant",
                    "text": nudge_text,
                    "is_final": True,
                })

                if config.BLAZE_API_KEY:
                    completed = await speak_sentence(
                        sentence=nudge_text,
                        blaze_tts=blaze_tts,
                        audio_source=audio_source,
                        coordinator=coordinator,
                        turn_id=turn_id,
                        room=room,
                    )
                    if completed and coordinator.is_turn_valid(turn_id):
                        coordinator.record_tts_complete(turn_id, nudge_text)
                        memory_mgr.add_assistant_turn(turn_id, nudge_text)
                else:
                    memory_mgr.add_assistant_turn(turn_id, nudge_text)

                silence_mgr.on_agent_speech_completed()
                await send_room_data(room, {
                    "type": "state",
                    "state": "ready",
                    "text": None,
                })
        except asyncio.CancelledError:
            pass
        except Exception as err:
            logger.error("Lỗi trong luồng giám sát adaptive silence: %s", err)

    tasks = [
        asyncio.create_task(forward_audio_to_stt_and_vad(), name="Audio.forward"),
        asyncio.create_task(monitor_vad_interruption(), name="Audio.vad_monitor"),
        asyncio.create_task(consume_stt_and_query_rag(), name="Audio.stt_consume"),
        asyncio.create_task(monitor_adaptive_silence(), name="Audio.adaptive_silence"),
    ]

    try:
        await asyncio.gather(*tasks)
    finally:
        try:
            room.off("data_received", on_control_data)
        except Exception:
            pass
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for t in list(control_tasks):
            t.cancel()
        await asyncio.gather(*control_tasks, return_exceptions=True)
        await stt_stream.aclose()
        await vad_stream.aclose()
        try:
            await audio_stream.aclose()
        except Exception as exc:
            logger.debug("Lỗi đóng audio_stream: %s", exc)
        logger.info("🛑 Đã đóng phiên hội thoại giọng nói cho: %s", participant.identity)


async def entrypoint(ctx: JobContext) -> None:
    """Entry point when LiveKit Server dispatches a job for this agent."""
    logger.info("==================================================")
    logger.info("🚀 TravelWise Voice Agent nhận job ID: %s", ctx.job.id)
    logger.info("📍 Phòng WebRTC: %s", ctx.room.name)
    logger.info("==================================================")

    # 1. Connect to the LiveKit Room
    await ctx.connect()
    logger.info("✅ Agent đã tham gia phòng '%s' thành công.", ctx.room.name)

    # 2. Register graceful shutdown hook
    async def on_shutdown():
        logger.info("🛑 Đang đóng kết nối Agent cho phòng %s...", ctx.room.name)

    ctx.add_shutdown_callback(on_shutdown)

    # 3. Initialize Services (Blaze STT, Blaze TTS, TravelWise RAG Client)
    blaze_stt = BlazeSTT(
        api_key=config.BLAZE_API_KEY,
        ws_url=config.BLAZE_STT_WS_URL,
        model=config.BLAZE_STT_MODEL,
        language=config.BLAZE_STT_LANGUAGE,
        sample_rate=config.BLAZE_STT_SAMPLE_RATE,
    )

    blaze_tts = BlazeTTS(
        api_key=config.BLAZE_API_KEY,
        ws_url=config.BLAZE_TTS_WS_URL,
        speaker_id=config.BLAZE_TTS_SPEAKER_ID,
        model=config.BLAZE_TTS_MODEL,
        speed=config.BLAZE_TTS_SPEED,
        audio_quality=config.BLAZE_TTS_AUDIO_QUALITY,
        audio_format=config.BLAZE_TTS_AUDIO_FORMAT,
        normalization=config.BLAZE_TTS_NORMALIZATION,
        sample_rate=24000,
        num_channels=1,
    )

    @ctx.room.on("data_received")
    def on_voice_settings_data(*args) -> None:
        if not args:
            return
        packet = args[0]
        raw_data = getattr(packet, "data", packet)
        if not isinstance(raw_data, bytes):
            return
        try:
            payload = json.loads(raw_data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if (
            not isinstance(payload, dict)
            or payload.get("type") != "command"
            or payload.get("command") != "set_voice_settings"
        ):
            return

        try:
            speaker_id = payload.get("speaker_id")
            speed = payload.get("speed")
            if not isinstance(speaker_id, str) or not isinstance(speed, str):
                raise ValueError("Invalid voice settings payload.")
            blaze_tts.update_voice_settings(speaker_id=speaker_id, speed=speed)
            logger.info(
                "Cập nhật giọng TTS: speaker=%s, speed=%s",
                blaze_tts.speaker_id,
                blaze_tts.speed,
            )
            response = {
                "type": "voice_settings",
                "status": "applied",
                "speaker_id": blaze_tts.speaker_id,
                "speed": blaze_tts.speed,
            }
        except ValueError as exc:
            logger.warning("Từ chối cài đặt giọng TTS: %s", exc)
            response = {
                "type": "voice_settings",
                "status": "rejected",
            }
        asyncio.create_task(send_room_data(ctx.room, response))

    rag_client = TravelWiseRAGClient(
        base_url=config.BACKEND_API_URL,
        jwt_secret=config.JWT_SECRET,
        jwt_algorithm=config.JWT_ALGORITHM,
    )
    # Pre-warm RAG HTTP pool and Blaze TTS persistent WebSocket immediately upon joining room
    rag_client.get_client()
    if config.BLAZE_API_KEY:
        asyncio.create_task(blaze_tts.get_or_connect_ws(), name="BlazeTTS.Prewarm")

    # 4. Create and publish WebRTC audio track (24kHz Mono)
    sample_rate = 24000
    audio_source = rtc.AudioSource(sample_rate=sample_rate, num_channels=1)
    audio_track = rtc.LocalAudioTrack.create_audio_track("travelwise-agent-audio", audio_source)

    publish_options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
    publication = await ctx.room.local_participant.publish_track(audio_track, publish_options)
    logger.info("🎙️ Agent đã publish Audio Track vào phòng: %s", publication.sid)

    # 5. Extract room-level initial conversation_id and shared session coordinator
    initial_conversation_id = extract_conversation_id(ctx.room.name)
    session_coordinator = ConversationCoordinator(conversation_id=initial_conversation_id)
    personality_engine = PersonalityEngine(PersonalityConfig(speaker_id=blaze_tts.speaker_id))
    session_memory = SessionMemoryManager()

    # 6. Listen for user audio tracks and attach RAG pipeline
    user_audio_tasks = []
    handled_track_ids: set[str] = set()
    participant_left = asyncio.Event()

    @ctx.room.on("participant_disconnected")
    def on_participant_disconnected(participant: rtc.RemoteParticipant):
        if not ctx.room.remote_participants:
            logger.info(
                "👋 Người dùng đã rời phòng '%s'; kết thúc job để phiên mới được tạo sạch.",
                ctx.room.name,
            )
            participant_left.set()
            try:
                ctx.shutdown("Participant left room")
            except Exception as exc:
                logger.debug("Lỗi khi shutdown job context: %s", exc)

    def attach_user_audio(
        track: rtc.Track,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if track.kind != rtc.TrackKind.KIND_AUDIO or track.sid in handled_track_ids:
            return

        handled_track_ids.add(track.sid)
        logger.info(
            "🎵 Nhận được Audio Track từ %s (Track ID: %s)",
            participant.identity,
            track.sid,
        )
        user_id = extract_user_id(participant)
        conv_id = extract_conversation_id(
            ctx.room.name,
            participant.metadata,
        ) or initial_conversation_id
        task = asyncio.create_task(
            process_user_audio_with_rag(
                track=track,
                participant=participant,
                room=ctx.room,
                blaze_stt=blaze_stt,
                blaze_tts=blaze_tts,
                rag_client=rag_client,
                audio_source=audio_source,
                initial_conversation_id=conv_id,
                user_id=user_id,
                coordinator=session_coordinator,
                personality_engine=personality_engine,
                memory_mgr=session_memory,
            )
        )
        user_audio_tasks.append(task)

    @ctx.room.on("track_subscribed")
    def on_track_subscribed(
        track: rtc.Track,
        pub: rtc.TrackPublication,
        participant: rtc.RemoteParticipant,
    ):
        attach_user_audio(track, participant)

    @ctx.room.on("track_unsubscribed")
    def on_track_unsubscribed(
        track: rtc.Track,
        pub: rtc.TrackPublication,
        participant: rtc.RemoteParticipant,
    ):
        if track.sid in handled_track_ids:
            handled_track_ids.discard(track.sid)
            logger.info("Track unsubscribed: %s từ %s (sẵn sàng kết nối lại)", track.sid, participant.identity)

    # The user may have published before the handler above was registered.
    # Attach already-subscribed audio tracks so the first utterance is not lost.
    for participant in ctx.room.remote_participants.values():
        for publication in participant.track_publications.values():
            if publication.kind != rtc.TrackKind.KIND_AUDIO:
                continue
            if publication.track is not None:
                attach_user_audio(publication.track, participant)
            elif not publication.subscribed:
                publication.set_subscribed(True)

    # 7. Play welcome voice and publish greeting transcript (cancellable on user barge-in)
    _greeting_played = False
    _greeting_lock = asyncio.Lock()

    async def play_welcome_voice():
        nonlocal _greeting_played
        async with _greeting_lock:
            if _greeting_played:
                return
            _greeting_played = True

        # Wait dynamically until at least one remote participant is present
        wait_start = time.perf_counter()
        while not ctx.room.remote_participants and (time.perf_counter() - wait_start < 5.0):
            await asyncio.sleep(0.1)

        # Allow 0.25s for WebRTC audio tracks & decoder pipelines to stabilize
        await asyncio.sleep(0.25)

        if session_coordinator.current_turn_id > 0:
            logger.info("Người dùng đã nói trước khi câu chào kịp phát, hủy phát chào.")
            return

        welcome_text = generate_proactive_greeting(blaze_tts.speaker_id)
        welcome_turn_id = session_coordinator.start_new_turn(welcome_text)
        logger.info("👋 [Proactive Greeting] Bắt đầu chào chủ động: '%s'", welcome_text)

        await send_room_data(ctx.room, {
            "type": "emotion",
            "emotion": "excited",
            "speaking_style": "enthusiastic",
            "dialogue_state": {
                "conversation_mode": "casual_conversation",
                "current_stage": "greeting_warmup",
                "user_goal": "proactive_greeting",
                "next_action": "listen_for_user_response",
            },
        })
        await send_room_data(ctx.room, {
            "type": "transcript",
            "role": "assistant",
            "text": welcome_text,
            "is_final": True,
        })
        if config.BLAZE_API_KEY:
            try:
                completed = await speak_sentence(
                    sentence=welcome_text,
                    blaze_tts=blaze_tts,
                    audio_source=audio_source,
                    coordinator=session_coordinator,
                    turn_id=welcome_turn_id,
                    room=ctx.room,
                )
                if completed and session_coordinator.is_turn_valid(welcome_turn_id):
                    session_coordinator.record_tts_complete(welcome_turn_id, welcome_text)
                    await send_room_data(ctx.room, {
                        "type": "state",
                        "state": "ready",
                        "text": None,
                    })
            except Exception as e:
                logger.error("Lỗi phát giọng chào: %s", e)
                session_coordinator.is_agent_thinking = False
                session_coordinator.is_agent_speaking = False
                await send_room_data(ctx.room, {
                    "type": "state",
                    "state": "ready",
                    "text": None,
                })
        else:
            logger.warning("BLAZE_API_KEY chưa có, phát âm thanh thử nghiệm 440Hz thay thế.")
            tone_frames = generate_test_tone_frames(frequency=440.0, duration=0.6, sample_rate=sample_rate)
            for frame in tone_frames:
                if not session_coordinator.is_turn_valid(welcome_turn_id):
                    break
                await audio_source.capture_frame(frame)
                await asyncio.sleep(0.02)
            session_coordinator.record_tts_complete(welcome_turn_id, welcome_text)
            await send_room_data(ctx.room, {
                "type": "state",
                "state": "ready",
                "text": None,
            })

    welcome_task = asyncio.create_task(play_welcome_voice(), name="Welcome.voice")
    session_coordinator.register_task(welcome_task)

    # 8. Wait for participant and keep room alive
    try:
        participant = await ctx.wait_for_participant()
        logger.info("👤 Người dùng đã kết nối vào phòng: %s (%s)", participant.identity, participant.name)
        while ctx.room.isconnected() and not participant_left.is_set():
            await asyncio.sleep(1.0)
    except asyncio.CancelledError:
        logger.info("Job bị hủy hoặc phòng đã đóng.")
    finally:
        welcome_task.cancel()
        await asyncio.gather(welcome_task, return_exceptions=True)
        for t in user_audio_tasks:
            t.cancel()
        await asyncio.gather(*user_audio_tasks, return_exceptions=True)
        await blaze_tts.aclose()
        await rag_client.aclose()
        logger.info("🏁 Phiên làm việc phòng '%s' kết thúc.", ctx.room.name)
