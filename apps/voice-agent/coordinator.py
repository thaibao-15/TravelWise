"""Real-time conversation turn coordinator, VAD interruption, and 14-point monotonic latency profiler."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger("travelwise.coordinator")


def _compute_percentile(values: List[float], percentile: float) -> float:
    """Compute percentile from sorted or unsorted list of floats."""
    if not values:
        return 0.0
    sorted_v = sorted(values)
    k = (len(sorted_v) - 1) * (percentile / 100.0)
    f = int(k)
    c = f + 1
    if c < len(sorted_v):
        return sorted_v[f] + (k - f) * (sorted_v[c] - sorted_v[f])
    return sorted_v[f]


@dataclass
class TurnMetrics:
    """Detailed 14-timestamp monotonic timing metrics for a single conversational turn.

    Never stores or logs API keys, sensitive credentials, or raw user audio buffers.
    """

    turn_id: int
    conversation_id: Optional[int] = None

    # 14 required monotonic timestamps (time.perf_counter())
    microphone_capture_started: Optional[float] = None
    user_speech_started: Optional[float] = None
    user_speech_ended: Optional[float] = None
    vad_endpoint_detected: Optional[float] = None
    stt_started: Optional[float] = None
    stt_partial_received: Optional[float] = None
    stt_final_received: Optional[float] = None
    llm_request_started: Optional[float] = None
    llm_first_token_received: Optional[float] = None
    llm_completed: Optional[float] = None
    tts_request_started: Optional[float] = None
    tts_first_audio_received: Optional[float] = None
    audio_playback_started: Optional[float] = None
    audio_playback_completed: Optional[float] = None

    # Preemptive generation & interruption tracking
    preemptive_hit: bool = False
    interrupted: bool = False
    interruption_duration_ms: Optional[float] = None
    question_text: str = ""
    answer_text: str = ""

    # Backward-compatible aliases used by existing tests
    @property
    def user_speech_end_time(self) -> Optional[float]:
        return self.user_speech_ended

    @user_speech_end_time.setter
    def user_speech_end_time(self, val: Optional[float]) -> None:
        self.user_speech_ended = val

    @property
    def stt_done_time(self) -> Optional[float]:
        return self.stt_final_received

    @stt_done_time.setter
    def stt_done_time(self, val: Optional[float]) -> None:
        self.stt_final_received = val

    @property
    def llm_first_chunk_time(self) -> Optional[float]:
        return self.llm_first_token_received

    @llm_first_chunk_time.setter
    def llm_first_chunk_time(self, val: Optional[float]) -> None:
        self.llm_first_token_received = val

    @property
    def tts_first_audio_time(self) -> Optional[float]:
        return self.tts_first_audio_received

    @tts_first_audio_time.setter
    def tts_first_audio_time(self, val: Optional[float]) -> None:
        self.tts_first_audio_received = val

    @property
    def tts_complete_time(self) -> Optional[float]:
        return self.audio_playback_completed

    @tts_complete_time.setter
    def tts_complete_time(self, val: Optional[float]) -> None:
        self.audio_playback_completed = val

    # Computed component latencies (ms)
    @property
    def vad_latency_ms(self) -> Optional[float]:
        """Time from user_speech_ended to vad_endpoint_detected."""
        if self.user_speech_ended is not None and self.vad_endpoint_detected is not None:
            return max(0.0, (self.vad_endpoint_detected - self.user_speech_ended) * 1000)
        return None

    @property
    def speech_end_to_stt_ms(self) -> Optional[float]:
        """STT finalization latency after user speech ended."""
        if self.user_speech_ended is not None and self.stt_final_received is not None:
            return max(0.0, (self.stt_final_received - self.user_speech_ended) * 1000)
        return None

    @property
    def stt_latency_ms(self) -> Optional[float]:
        return self.speech_end_to_stt_ms

    @property
    def llm_ttft_ms(self) -> Optional[float]:
        """LLM Time To First Token from llm_request_started (or stt_final_received)."""
        anchor = self.llm_request_started or self.stt_final_received
        if anchor is not None and self.llm_first_token_received is not None:
            return max(0.0, (self.llm_first_token_received - anchor) * 1000)
        return None

    @property
    def stt_to_llm_ms(self) -> Optional[float]:
        """Perceived time from STT completion to LLM first token (can be ~0ms on preemptive hit)."""
        if self.stt_final_received is not None and self.llm_first_token_received is not None:
            return max(0.0, (self.llm_first_token_received - self.stt_final_received) * 1000)
        return self.llm_ttft_ms

    @property
    def tts_ttfb_ms(self) -> Optional[float]:
        """TTS Time To First Byte/Audio from tts_request_started (or llm_first_token_received)."""
        anchor = self.tts_request_started or self.llm_first_token_received
        if anchor is not None and self.tts_first_audio_received is not None:
            return max(0.0, (self.tts_first_audio_received - anchor) * 1000)
        return None

    @property
    def llm_to_tts_first_audio_ms(self) -> Optional[float]:
        if self.llm_first_token_received is not None and self.tts_first_audio_received is not None:
            return max(0.0, (self.tts_first_audio_received - self.llm_first_token_received) * 1000)
        return self.tts_ttfb_ms

    @property
    def audio_playback_latency_ms(self) -> Optional[float]:
        """Time from first TTS audio chunk received to WebRTC/speaker playback start."""
        if self.tts_first_audio_received is not None and self.audio_playback_started is not None:
            return max(0.0, (self.audio_playback_started - self.tts_first_audio_received) * 1000)
        return 0.0 if self.tts_first_audio_received is not None else None

    @property
    def speech_end_to_first_audio_ms(self) -> Optional[float]:
        """Total End-to-End response latency: user_speech_ended to audio_playback_started / tts_first_audio_received."""
        playback_ts = self.audio_playback_started or self.tts_first_audio_received
        if self.user_speech_ended is not None and playback_ts is not None:
            return max(0.0, (playback_ts - self.user_speech_ended) * 1000)
        return None

    @property
    def end_to_end_latency_ms(self) -> Optional[float]:
        return self.speech_end_to_first_audio_ms

    def to_dict(self) -> Dict[str, Any]:
        """Serialize metrics for telemetry and LiveKit Data Channel transmission."""
        return {
            "conversation_id": self.conversation_id,
            "turn_id": self.turn_id,
            "preemptive_hit": self.preemptive_hit,
            "vad_latency_ms": self.vad_latency_ms,
            "speech_end_to_stt_ms": self.speech_end_to_stt_ms,
            "stt_to_llm_ms": self.stt_to_llm_ms,
            "llm_ttft_ms": self.llm_ttft_ms,
            "llm_to_tts_first_audio_ms": self.llm_to_tts_first_audio_ms,
            "tts_ttfb_ms": self.tts_ttfb_ms,
            "audio_playback_latency_ms": self.audio_playback_latency_ms,
            "end_to_end_ms": self.speech_end_to_first_audio_ms,
            "interrupted": self.interrupted,
            "interruption_duration_ms": self.interruption_duration_ms,
        }


class ConversationCoordinator:
    """Coordinates turn lifecycle, interruption handling, VAD events, preemptive tasks, and latency metrics."""

    def __init__(
        self,
        conversation_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> None:
        self.conversation_id: Optional[int] = conversation_id
        self.user_id: Optional[int] = user_id

        self.current_turn_id: int = 0
        self.is_agent_speaking: bool = False
        self.is_agent_thinking: bool = False

        self._active_tasks: List[asyncio.Task] = []
        self._preemptive_tasks: List[asyncio.Task] = []
        self._interruption_event = asyncio.Event()

        self.metrics_history: List[TurnMetrics] = []
        self._current_metrics: Optional[TurnMetrics] = None

        # Pending session-level timestamps captured before start_new_turn() is called
        self._microphone_capture_started_ts: Optional[float] = None
        self._pending_speech_started_ts: Optional[float] = None
        self._pending_speech_ended_ts: Optional[float] = None
        self._pending_vad_endpoint_ts: Optional[float] = None
        self._pending_stt_started_ts: Optional[float] = None
        self._pending_stt_partial_ts: Optional[float] = None

        self._lock = asyncio.Lock()

    @property
    def is_busy(self) -> bool:
        """Return True if agent is actively thinking or speaking."""
        return self.is_agent_speaking or self.is_agent_thinking

    def record_microphone_capture_started(self, timestamp: Optional[float] = None) -> None:
        self._microphone_capture_started_ts = timestamp or time.perf_counter()

    def record_user_speech_started(self, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        self._pending_speech_started_ts = ts
        if self._pending_stt_started_ts is None:
            self._pending_stt_started_ts = ts

    def record_stt_partial(self, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        if self._pending_stt_partial_ts is None:
            self._pending_stt_partial_ts = ts

    def record_vad_endpoint_detected(self, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        self._pending_vad_endpoint_ts = ts
        if self._current_metrics:
            self._current_metrics.vad_endpoint_detected = ts

    def start_new_turn(self, question: str = "", preemptive_hit: bool = False) -> int:
        """Start a new turn, advancing turn_id so previous in-flight tasks are discarded."""
        self.current_turn_id += 1
        turn_id = self.current_turn_id

        self.is_agent_thinking = True
        self.is_agent_speaking = False

        metrics = TurnMetrics(
            turn_id=turn_id,
            conversation_id=self.conversation_id,
            microphone_capture_started=self._microphone_capture_started_ts,
            user_speech_started=self._pending_speech_started_ts,
            user_speech_ended=self._pending_speech_ended_ts,
            vad_endpoint_detected=self._pending_vad_endpoint_ts,
            stt_started=self._pending_stt_started_ts,
            stt_partial_received=self._pending_stt_partial_ts,
            preemptive_hit=preemptive_hit,
            question_text=question,
        )
        self._current_metrics = metrics
        self.metrics_history.append(metrics)

        # Reset pending per-utterance timestamps
        self._pending_speech_started_ts = None
        self._pending_speech_ended_ts = None
        self._pending_vad_endpoint_ts = None
        self._pending_stt_started_ts = None
        self._pending_stt_partial_ts = None

        self._interruption_event.clear()
        logger.debug("Turn %d started (conv_id=%s, preemptive=%s): '%s'", turn_id, self.conversation_id, preemptive_hit, question[:50])
        return turn_id

    def record_user_speech_end(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        """Record the precise moment VAD detected the user finished speaking."""
        ts = timestamp or time.perf_counter()
        self._pending_speech_ended_ts = ts
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            self._current_metrics.user_speech_ended = ts
            if self._current_metrics.vad_endpoint_detected is None:
                self._current_metrics.vad_endpoint_detected = ts

    def record_stt_done(self, turn_id: int, question: str, timestamp: Optional[float] = None) -> None:
        """Record the moment STT finalized the transcript."""
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            self._current_metrics.stt_final_received = ts
            self._current_metrics.question_text = question
            if not self._current_metrics.user_speech_ended:
                self._current_metrics.user_speech_ended = ts
            if not self._current_metrics.vad_endpoint_detected:
                self._current_metrics.vad_endpoint_detected = ts

    def record_llm_request_started(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            if not self._current_metrics.llm_request_started:
                self._current_metrics.llm_request_started = ts

    def record_llm_first_chunk(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        """Record the moment LLM/RAG yielded the first token or sentence."""
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            if not self._current_metrics.llm_first_token_received:
                self._current_metrics.llm_first_token_received = ts

    def record_llm_completed(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            self._current_metrics.llm_completed = ts

    def record_tts_request_started(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            if not self._current_metrics.tts_request_started:
                self._current_metrics.tts_request_started = ts

    def record_tts_first_audio(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        """Record the moment the first PCM audio frame was received and pushed to WebRTC playback."""
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            if not self._current_metrics.tts_first_audio_received:
                self._current_metrics.tts_first_audio_received = ts
                self._current_metrics.audio_playback_started = ts
                self.is_agent_thinking = False
                self.is_agent_speaking = True
                self._log_turn_latency(self._current_metrics)

    def record_audio_playback_started(self, turn_id: int, timestamp: Optional[float] = None) -> None:
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            self._current_metrics.audio_playback_started = ts

    def record_tts_complete(self, turn_id: int, answer: str, timestamp: Optional[float] = None) -> None:
        """Record speech playback completion for this turn."""
        ts = timestamp or time.perf_counter()
        if self._current_metrics and self._current_metrics.turn_id == turn_id:
            self._current_metrics.audio_playback_completed = ts
            self._current_metrics.answer_text = answer
        self.is_agent_thinking = False
        self.is_agent_speaking = False

    def is_turn_valid(self, turn_id: int) -> bool:
        """Check if turn_id is still current (has not been superseded by an interruption)."""
        return turn_id == self.current_turn_id and not self._interruption_event.is_set()

    def cancel_preemptive_tasks(self, reason: str = "Transcript changed") -> int:
        """Cancel all speculative preemptive generation tasks immediately."""
        cancelled = 0
        for task in list(self._preemptive_tasks):
            if not task.done():
                task.cancel()
                cancelled += 1
        self._preemptive_tasks.clear()
        if cancelled > 0:
            logger.debug("🔄 [Preemptive Cancelled] Hủy %d tác vụ dự đoán sớm (%s)", cancelled, reason)
        return cancelled

    def register_preemptive_task(self, task: asyncio.Task) -> None:
        self._preemptive_tasks.append(task)
        task.add_done_callback(lambda t: self._preemptive_tasks.remove(t) if t in self._preemptive_tasks else None)

    def handle_interruption(self, reason: str = "User voice detected") -> float:
        """Execute instantaneous cancellation of active speech, LLM, TTS & preemptive tasks.

        Returns:
            Cancellation duration in milliseconds.
        """
        start = time.perf_counter()
        old_turn_id = self.current_turn_id

        if self._current_metrics:
            self._current_metrics.interrupted = True

        self._interruption_event.set()
        self.is_agent_thinking = False
        self.is_agent_speaking = False

        # Advance turn_id immediately so any ongoing callbacks discard frames
        self.current_turn_id += 1

        cancelled_count = self.cancel_preemptive_tasks(reason=reason)
        for task in list(self._active_tasks):
            if not task.done():
                task.cancel()
                cancelled_count += 1
        self._active_tasks.clear()

        cancellation_duration_ms = (time.perf_counter() - start) * 1000
        if self._current_metrics:
            self._current_metrics.interruption_duration_ms = cancellation_duration_ms

        logger.info(
            "🛑 [Interruption Confirmed] Đã hủy lượt %d trong %.2fms (%d tasks bị dừng, lý do: %s). Context bảo toàn: conv_id=%s",
            old_turn_id,
            cancellation_duration_ms,
            cancelled_count,
            reason,
            self.conversation_id,
        )
        return cancellation_duration_ms

    def register_task(self, task: asyncio.Task) -> None:
        """Register a background Task to be cancelled upon interruption."""
        self._active_tasks.append(task)
        task.add_done_callback(lambda t: self._active_tasks.remove(t) if t in self._active_tasks else None)

    def update_conversation_id(self, conv_id: Optional[int]) -> None:
        """Update conversation_id without losing context."""
        if conv_id is not None:
            self.conversation_id = conv_id
            if self._current_metrics:
                self._current_metrics.conversation_id = conv_id

    def get_latency_summary(self) -> Dict[str, Any]:
        """Aggregate P50, P95, P99 metrics across all recorded turns."""
        e2e_vals = [m.speech_end_to_first_audio_ms for m in self.metrics_history if m.speech_end_to_first_audio_ms is not None]
        vad_vals = [m.vad_latency_ms for m in self.metrics_history if m.vad_latency_ms is not None]
        stt_vals = [m.speech_end_to_stt_ms for m in self.metrics_history if m.speech_end_to_stt_ms is not None]
        llm_vals = [m.llm_ttft_ms for m in self.metrics_history if m.llm_ttft_ms is not None]
        tts_vals = [m.tts_ttfb_ms for m in self.metrics_history if m.tts_ttfb_ms is not None]
        play_vals = [m.audio_playback_latency_ms for m in self.metrics_history if m.audio_playback_latency_ms is not None]
        intr_vals = [m.interruption_duration_ms for m in self.metrics_history if m.interruption_duration_ms is not None]

        def stats(arr: List[float]) -> Dict[str, float]:
            if not arr:
                return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "min": 0.0, "max": 0.0, "avg": 0.0, "count": 0}
            return {
                "p50": round(_compute_percentile(arr, 50), 1),
                "p95": round(_compute_percentile(arr, 95), 1),
                "p99": round(_compute_percentile(arr, 99), 1),
                "min": round(min(arr), 1),
                "max": round(max(arr), 1),
                "avg": round(sum(arr) / len(arr), 1),
                "count": len(arr),
            }

        return {
            "conversation_id": self.conversation_id,
            "total_turns": len(self.metrics_history),
            "end_to_end_ms": stats(e2e_vals),
            "vad_latency_ms": stats(vad_vals),
            "turn_detection_stt_ms": stats(stt_vals),
            "llm_ttft_ms": stats(llm_vals),
            "tts_ttfb_ms": stats(tts_vals),
            "audio_playback_latency_ms": stats(play_vals),
            "interruption_response_ms": stats(intr_vals),
        }

    def _log_turn_latency(self, m: TurnMetrics) -> None:
        """Print detailed 14-point latency breakdown keyed by conversation_id and turn_id."""
        vad_ms = m.vad_latency_ms
        stt_ms = m.speech_end_to_stt_ms
        llm_ms = m.llm_ttft_ms
        tts_ms = m.tts_ttfb_ms
        play_ms = m.audio_playback_latency_ms
        e2e_ms = m.speech_end_to_first_audio_ms

        logger.info("=================================================================")
        logger.info(
            "⏱️ [BÁO CÁO ĐỘ TRỄ LƯỢT %d | conv_id=%s | preemptive=%s]",
            m.turn_id,
            m.conversation_id,
            m.preemptive_hit,
        )
        if vad_ms is not None:
            logger.info("  1. VAD Endpoint Latency: %.1fms", vad_ms)
        if stt_ms is not None:
            logger.info("  2. Kết thúc giọng nói → STT Final: %.1fms", stt_ms)
        if llm_ms is not None:
            logger.info("  3. LLM Time To First Token (TTFT): %.1fms", llm_ms)
        if tts_ms is not None:
            logger.info("  4. TTS Time To First Audio (TTFB/TTFA): %.1fms", tts_ms)
        if play_ms is not None:
            logger.info("  5. Audio Playback Buffer Latency: %.1fms", play_ms)
        if e2e_ms is not None:
            logger.info("  🎯 6. End-to-End (Kết thúc nói → Phát âm thanh đầu tiên): %.1fms", e2e_ms)
        logger.info("=================================================================")
