"""Centralized Emotion Engine for TravelWise AI Emotional Voice Companion.

Implements:
- EmotionState (10 canonical states: NEUTRAL, HAPPY, EXCITED, PLAYFUL, CURIOUS, SURPRISED, EMPATHETIC, SAD, CONCERNED, CALM)
- VoiceExpressionConfig & AvatarExpressionConfig
- EmotionEvent (standardized v1 emotion_event protocol)
- EmotionAnalyzer (multi-signal contextual & affective valence/arousal analysis)
- EmotionSelector (selects primary, secondary, intensity, voice & avatar configs with safety gating)
- EmotionManager (turn-ordered state machine with stale-turn protection & interruption reset)
- EmotionPublisher (deduplicated LiveKit data channel publisher)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import logging
import re
import time
from typing import Any, Callable, Coroutine, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger("travelwise.emotion")


class EmotionState(str, Enum):
    NEUTRAL = "neutral"
    HAPPY = "happy"
    EXCITED = "excited"
    PLAYFUL = "playful"
    CURIOUS = "curious"
    SURPRISED = "surprised"
    EMPATHETIC = "empathetic"
    SAD = "sad"
    CONCERNED = "concerned"
    CALM = "calm"

    @classmethod
    def from_raw(cls, raw: Optional[str]) -> EmotionState:
        if not raw:
            return cls.NEUTRAL
        cleaned = raw.strip().lower()
        aliases = {
            "neutral": cls.NEUTRAL,
            "idle": cls.NEUTRAL,
            "happy": cls.HAPPY,
            "joy": cls.HAPPY,
            "excited": cls.EXCITED,
            "enthusiastic": cls.EXCITED,
            "playful": cls.PLAYFUL,
            "witty": cls.PLAYFUL,
            "teasing": cls.PLAYFUL,
            "curious": cls.CURIOUS,
            "inquisitive": cls.CURIOUS,
            "surprised": cls.SURPRISED,
            "amazed": cls.SURPRISED,
            "empathetic": cls.EMPATHETIC,
            "caring": cls.EMPATHETIC,
            "sad": cls.SAD,
            "sorrow": cls.SAD,
            "disappointed": cls.SAD,
            "concerned": cls.CONCERNED,
            "serious": cls.CONCERNED,
            "worried": cls.CONCERNED,
            "calm": cls.CALM,
            "storytelling": cls.CALM,
            "relaxed": cls.CALM,
        }
        return aliases.get(cleaned, cls.HAPPY)


@dataclass(frozen=True)
class VoiceExpressionConfig:
    """Voice prosody and affective delivery parameters."""

    style: str = "warm_friendly"
    intonation: str = "natural"
    pacing: str = "normal"
    warmth: float = 0.85

    def to_dict(self) -> Dict[str, Any]:
        return {
            "style": self.style,
            "intonation": self.intonation,
            "pacing": self.pacing,
            "warmth": self.warmth,
        }


@dataclass(frozen=True)
class AvatarExpressionConfig:
    """Facial expression, eye/eyebrow/mouth weights, and skeletal head gesture."""

    expression: str = "smile"
    gesture: str = "gentle_nod"
    eye_state: str = "normal"
    eyebrow_state: str = "relaxed"
    mouth_shape: str = "soft_smile"
    head_movement: str = "idle_sway"
    duration_ms: int = 2400

    def to_dict(self) -> Dict[str, Any]:
        return {
            "expression": self.expression,
            "gesture": self.gesture,
            "eye_state": self.eye_state,
            "eyebrow_state": self.eyebrow_state,
            "mouth_shape": self.mouth_shape,
            "head_movement": self.head_movement,
            "duration_ms": self.duration_ms,
        }


_VOICE_CONFIG_MAP: Dict[EmotionState, VoiceExpressionConfig] = {
    EmotionState.NEUTRAL: VoiceExpressionConfig(style="neutral", intonation="balanced", pacing="normal", warmth=0.7),
    EmotionState.HAPPY: VoiceExpressionConfig(style="warm_friendly", intonation="bright", pacing="normal", warmth=0.9),
    EmotionState.EXCITED: VoiceExpressionConfig(style="enthusiastic", intonation="energetic_rising", pacing="upbeat", warmth=0.95),
    EmotionState.PLAYFUL: VoiceExpressionConfig(style="playful", intonation="lively_witty", pacing="dynamic", warmth=0.9),
    EmotionState.CURIOUS: VoiceExpressionConfig(style="inquisitive", intonation="questioning_tilt", pacing="measured", warmth=0.85),
    EmotionState.SURPRISED: VoiceExpressionConfig(style="expressive_surprise", intonation="exclamatory", pacing="upbeat", warmth=0.88),
    EmotionState.EMPATHETIC: VoiceExpressionConfig(style="gentle_empathetic", intonation="soft_caring", pacing="slow_gentle", warmth=1.0),
    EmotionState.SAD: VoiceExpressionConfig(style="compassionate_soft", intonation="low_warm", pacing="slow_gentle", warmth=0.95),
    EmotionState.CONCERNED: VoiceExpressionConfig(style="clear_serious", intonation="steady_focused", pacing="clear_measured", warmth=0.85),
    EmotionState.CALM: VoiceExpressionConfig(style="calm_soothing", intonation="smooth_narrative", pacing="relaxed", warmth=0.85),
}

_AVATAR_CONFIG_MAP: Dict[EmotionState, AvatarExpressionConfig] = {
    EmotionState.NEUTRAL: AvatarExpressionConfig(
        expression="neutral",
        gesture="idle_breathing",
        eye_state="relaxed_blink",
        eyebrow_state="neutral",
        mouth_shape="relaxed",
        head_movement="subtle_sway",
        duration_ms=2000,
    ),
    EmotionState.HAPPY: AvatarExpressionConfig(
        expression="smile",
        gesture="warm_nod",
        eye_state="bright_eyes",
        eyebrow_state="soft_arch",
        mouth_shape="happy_smile",
        head_movement="friendly_nod",
        duration_ms=2500,
    ),
    EmotionState.EXCITED: AvatarExpressionConfig(
        expression="big_smile",
        gesture="enthusiastic_wave",
        eye_state="wide_sparkle",
        eyebrow_state="raised_high",
        mouth_shape="open_grin",
        head_movement="upbeat_bob",
        duration_ms=3000,
    ),
    EmotionState.PLAYFUL: AvatarExpressionConfig(
        expression="smile",
        gesture="head_tilt",
        eye_state="playful_wink",
        eyebrow_state="asymmetric_arch",
        mouth_shape="playful_grin",
        head_movement="head_tilt_right",
        duration_ms=2800,
    ),
    EmotionState.CURIOUS: AvatarExpressionConfig(
        expression="inquisitive",
        gesture="head_tilt",
        eye_state="focused_gaze",
        eyebrow_state="curious_raise",
        mouth_shape="slight_smile",
        head_movement="head_tilt_left",
        duration_ms=2600,
    ),
    EmotionState.SURPRISED: AvatarExpressionConfig(
        expression="amazed",
        gesture="lean_back",
        eye_state="wide_open",
        eyebrow_state="high_arch",
        mouth_shape="round_oh",
        head_movement="quick_lift",
        duration_ms=2200,
    ),
    EmotionState.EMPATHETIC: AvatarExpressionConfig(
        expression="caring_smile",
        gesture="gentle_lean",
        eye_state="soft_gaze",
        eyebrow_state="empathetic_slope",
        mouth_shape="gentle_curve",
        head_movement="slow_tilt",
        duration_ms=3000,
    ),
    EmotionState.SAD: AvatarExpressionConfig(
        expression="soft_sympathy",
        gesture="comforting_nod",
        eye_state="gentle_downcast",
        eyebrow_state="inner_raise",
        mouth_shape="soft_downturn",
        head_movement="slow_lower",
        duration_ms=3200,
    ),
    EmotionState.CONCERNED: AvatarExpressionConfig(
        expression="attentive_concern",
        gesture="focused_lean",
        eye_state="alert_steady",
        eyebrow_state="furrowed_concern",
        mouth_shape="neutral_firm",
        head_movement="steady_forward",
        duration_ms=3000,
    ),
    EmotionState.CALM: AvatarExpressionConfig(
        expression="serene_smile",
        gesture="relaxed_posture",
        eye_state="calm_blink",
        eyebrow_state="smooth_relaxed",
        mouth_shape="serene_curve",
        head_movement="smooth_sway",
        duration_ms=2600,
    ),
}


def format_turn_id(turn_id: int | str) -> Tuple[str, int]:
    """Normalize turn_id into both standardized string 'turn_001' and integer counter."""
    if isinstance(turn_id, int):
        return f"turn_{turn_id:03d}", turn_id
    raw = str(turn_id).strip()
    digits = re.findall(r"\d+", raw)
    num = int(digits[-1]) if digits else 0
    if raw.startswith("turn_"):
        return raw, num
    return f"turn_{num:03d}", num


@dataclass
class EmotionEvent:
    """Standardized v1 Emotion Event for synchronizing Audio & Avatar with Flutter."""

    turn_id: str
    numeric_turn_id: int
    primary: EmotionState
    secondary: Optional[EmotionState] = None
    intensity: float = 0.8
    voice: VoiceExpressionConfig = field(default_factory=VoiceExpressionConfig)
    avatar: AvatarExpressionConfig = field(default_factory=AvatarExpressionConfig)
    version: int = 1
    timestamp: float = field(default_factory=time.time)

    def to_payload(self) -> Dict[str, Any]:
        return {
            "type": "emotion_event",
            "version": self.version,
            "turn_id": self.turn_id,
            "numeric_turn_id": self.numeric_turn_id,
            "emotion": {
                "primary": self.primary.value,
                "secondary": self.secondary.value if self.secondary else None,
                "intensity": round(float(self.intensity), 2),
            },
            "voice": self.voice.to_dict(),
            "avatar": self.avatar.to_dict(),
            "timestamp": self.timestamp,
        }


@dataclass
class AffectiveAnalysisResult:
    """Multi-signal affective analysis output from EmotionAnalyzer."""

    valence: float  # -1.0 (negative/distress) to +1.0 (joyful/enthusiastic)
    arousal: float  # 0.0 (calm/serene) to 1.0 (high energy/urgent)
    is_safety_or_urgent: bool = False
    is_user_sad_or_down: bool = False
    is_user_tired_or_stressed: bool = False
    is_inquisitive: bool = False
    is_playful_banter: bool = False
    is_surprise_trigger: bool = False
    llm_suggested_emotion: Optional[EmotionState] = None
    context_topic: Optional[str] = None


class EmotionAnalyzer:
    """Analyzes conversational context, turn trajectory, user affect, and Gemini metadata.

    Combines:
    1. Multi-turn conversational memory and topic progression.
    2. Gemini/RAG dialogue_state & emotion metadata when available.
    3. Prosodic punctuation & structural intent cues (questions, exclamations, ellipsis).
    4. Semantic affective clusters (safety/emergency, sadness/disappointment, fatigue, humor, discovery).
    """

    _URGENT_CONCERN_CUES = (
        "cấp cứu", "bệnh viện", "tai nạn", "công an", "mất đồ", "mất ví", "mất hộ chiếu",
        "bị thương", "khẩn cấp", "cứu", "nguy hiểm", "lừa đảo", "bị lạc", "đau bụng", "sốt",
    )
    _SADNESS_CUES = (
        "buồn quá", "đang buồn", "thất tình", "cô đơn", "chán nản", "tệ quá", "hủy chuyến",
        "không đi được nữa", "khóc", "tủi thân", "mất vui", "thất vọng", "buồn ghê",
    )
    _EMPATHY_FATIGUE_CUES = (
        "mệt quá", "mỏi chân", "buồn ngủ", "lười đi", "kiệt sức", "mưa suốt", "mưa to quá",
        "say xe", "nắng gắt", "đau chân", "muốn nghỉ", "hết sức",
    )
    _SURPRISE_CUES = (
        "thật á", "thật không", "không ngờ", "bất ngờ", "oa", "wow", "đỉnh vậy", "lạ vậy",
        "sao có thể", "ảo thật", "kinh ngạc",
    )
    _PLAYFUL_BANTER_CUES = (
        "trêu", "đùa", "hài", "vui tính", "cà khịa", "chém gió", "ăn sập", "cháy phố",
        "sống ảo", "đố vui", "chơi quiz", "thử thách", "lém lỉnh", "dễ thương",
    )
    _EXCITED_DISCOVERY_CUES = (
        "tuyệt vời", "hào hứng", "mong chờ", "lên lịch trình", "tạo lịch trình", "đi ngay",
        "thích quá", "mê quá", "xuất sắc", "đẹp mê hồn", "khám phá ngay",
    )

    def analyze(
        self,
        user_text: str = "",
        assistant_text: str = "",
        dialogue_state: Optional[Dict[str, Any]] = None,
        raw_llm_emotion: Optional[str] = None,
        recent_turns: Optional[Sequence[Any]] = None,
        active_topic: Optional[str] = None,
    ) -> AffectiveAnalysisResult:
        u_clean = (user_text or "").strip().lower()
        a_clean = (assistant_text or "").strip().lower()
        combined = f"{u_clean} {a_clean}".strip()

        # 1. Extract LLM / DialogueManager emotion signal if provided
        llm_emotion: Optional[EmotionState] = None
        if raw_llm_emotion:
            llm_emotion = EmotionState.from_raw(raw_llm_emotion)
        elif dialogue_state and isinstance(dialogue_state, dict) and dialogue_state.get("emotion"):
            llm_emotion = EmotionState.from_raw(str(dialogue_state.get("emotion")))

        # 2. Check safety/emergency concern first (highest priority)
        is_urgent = any(c in u_clean for c in self._URGENT_CONCERN_CUES)
        if is_urgent:
            return AffectiveAnalysisResult(
                valence=-0.75,
                arousal=0.85,
                is_safety_or_urgent=True,
                llm_suggested_emotion=EmotionState.CONCERNED,
                context_topic=active_topic,
            )

        # 3. Check user sadness / emotional distress
        is_sad = any(c in u_clean for c in self._SADNESS_CUES)
        if is_sad:
            return AffectiveAnalysisResult(
                valence=-0.65,
                arousal=0.30,
                is_user_sad_or_down=True,
                llm_suggested_emotion=EmotionState.SAD,
                context_topic=active_topic,
            )

        # 4. Check user fatigue / travel inconvenience -> empathetic warmth
        is_tired = any(c in u_clean for c in self._EMPATHY_FATIGUE_CUES)
        if is_tired:
            return AffectiveAnalysisResult(
                valence=-0.25,
                arousal=0.35,
                is_user_tired_or_stressed=True,
                llm_suggested_emotion=EmotionState.EMPATHETIC,
                context_topic=active_topic,
            )

        # 5. Evaluate conversational trajectory & structural cues
        has_question = "?" in user_text or any(
            w in u_clean for w in ("ở đâu", "thế nào", "ra sao", "tại sao", "vì sao", "mấy giờ", "bao nhiêu", "có gì")
        )
        has_exclamation = "!" in user_text or "!" in assistant_text
        is_surprise = any(c in combined for c in self._SURPRISE_CUES)
        is_playful = any(c in combined for c in self._PLAYFUL_BANTER_CUES)
        is_excited = any(c in combined for c in self._EXCITED_DISCOVERY_CUES)

        # Incorporate multi-turn momentum (if user has engaged across multiple turns, boost warmth/arousal)
        turn_count = len(recent_turns) if recent_turns else 0
        momentum_boost = min(0.15, turn_count * 0.03)

        valence = 0.55 + momentum_boost
        arousal = 0.55 + (0.15 if has_exclamation else 0.0)

        if is_excited:
            valence = min(1.0, valence + 0.3)
            arousal = min(1.0, arousal + 0.3)
        elif is_playful:
            valence = min(1.0, valence + 0.25)
            arousal = min(0.95, arousal + 0.2)
        elif is_surprise:
            arousal = min(1.0, arousal + 0.35)

        return AffectiveAnalysisResult(
            valence=round(valence, 2),
            arousal=round(arousal, 2),
            is_safety_or_urgent=False,
            is_user_sad_or_down=False,
            is_user_tired_or_stressed=False,
            is_inquisitive=has_question and not is_excited,
            is_playful_banter=is_playful,
            is_surprise_trigger=is_surprise,
            llm_suggested_emotion=llm_emotion,
            context_topic=active_topic,
        )


class EmotionSelector:
    """Selects primary emotion, secondary emotion, intensity, and voice/avatar expression configs."""

    def select(
        self,
        analysis: AffectiveAnalysisResult,
        turn_id: int | str = 1,
        previous_emotion: EmotionState = EmotionState.NEUTRAL,
    ) -> EmotionEvent:
        str_turn_id, num_turn_id = format_turn_id(turn_id)

        # 1. Safety / Urgent situations -> CONCERNED + CALM secondary (Never playful!)
        if analysis.is_safety_or_urgent:
            primary = EmotionState.CONCERNED
            secondary: Optional[EmotionState] = EmotionState.CALM
            intensity = 0.90
        # 2. User expresses sadness or disappointment -> SAD + EMPATHETIC secondary
        elif analysis.is_user_sad_or_down:
            primary = EmotionState.SAD
            secondary = EmotionState.EMPATHETIC
            intensity = 0.85
        # 3. User is tired, raining, or stressed -> EMPATHETIC + CALM secondary
        elif analysis.is_user_tired_or_stressed:
            primary = EmotionState.EMPATHETIC
            secondary = EmotionState.CALM
            intensity = 0.82
        # 4. Surprise trigger -> SURPRISED + EXCITED secondary
        elif analysis.is_surprise_trigger:
            primary = EmotionState.SURPRISED
            secondary = EmotionState.EXCITED
            intensity = 0.85
        # 5. Playful banter / food / quiz -> PLAYFUL + HAPPY secondary
        elif analysis.is_playful_banter:
            primary = EmotionState.PLAYFUL
            secondary = EmotionState.HAPPY
            intensity = 0.84
        # 6. High arousal & positive valence -> EXCITED + HAPPY secondary
        elif analysis.arousal >= 0.78 and analysis.valence >= 0.75:
            primary = EmotionState.EXCITED
            secondary = EmotionState.HAPPY
            intensity = 0.88
        # 7. Curious inquiry / exploration question -> CURIOUS + PLAYFUL secondary
        elif analysis.is_inquisitive:
            primary = EmotionState.CURIOUS
            secondary = EmotionState.PLAYFUL
            intensity = 0.78
        # 8. Respect explicit Gemini / DialogueManager suggestion if present
        elif analysis.llm_suggested_emotion is not None:
            primary = analysis.llm_suggested_emotion
            secondary = EmotionState.HAPPY if primary != EmotionState.HAPPY else EmotionState.PLAYFUL
            intensity = 0.80
        # 9. Default warm companion -> HAPPY or PLAYFUL
        else:
            primary = EmotionState.HAPPY if previous_emotion == EmotionState.PLAYFUL else EmotionState.PLAYFUL
            secondary = EmotionState.HAPPY if primary == EmotionState.PLAYFUL else EmotionState.PLAYFUL
            intensity = 0.76

        voice_cfg = _VOICE_CONFIG_MAP.get(primary, _VOICE_CONFIG_MAP[EmotionState.HAPPY])
        avatar_cfg = _AVATAR_CONFIG_MAP.get(primary, _AVATAR_CONFIG_MAP[EmotionState.HAPPY])

        return EmotionEvent(
            turn_id=str_turn_id,
            numeric_turn_id=num_turn_id,
            primary=primary,
            secondary=secondary,
            intensity=intensity,
            voice=voice_cfg,
            avatar=avatar_cfg,
        )


class EmotionManager:
    """Central session emotion state controller with turn-ordering and interruption handling."""

    def __init__(self) -> None:
        self.analyzer = EmotionAnalyzer()
        self.selector = EmotionSelector()
        self.current_emotion: EmotionState = EmotionState.NEUTRAL
        self.secondary_emotion: Optional[EmotionState] = None
        self.current_intensity: float = 0.5
        self.latest_numeric_turn_id: int = 0
        self.last_event: Optional[EmotionEvent] = None
        self.history: List[EmotionEvent] = []

    def process_turn(
        self,
        turn_id: int | str,
        user_text: str = "",
        assistant_text: str = "",
        dialogue_state: Optional[Dict[str, Any]] = None,
        raw_llm_emotion: Optional[str] = None,
        recent_turns: Optional[Sequence[Any]] = None,
        active_topic: Optional[str] = None,
    ) -> Optional[EmotionEvent]:
        """Analyze turn context, select emotion, and guard against stale turns."""
        _, num_turn = format_turn_id(turn_id)
        if num_turn < self.latest_numeric_turn_id:
            logger.debug(
                "⏭️ [EmotionManager] Bỏ qua sự kiện cảm xúc cũ (turn=%d < latest=%d)",
                num_turn,
                self.latest_numeric_turn_id,
            )
            return None

        analysis = self.analyzer.analyze(
            user_text=user_text,
            assistant_text=assistant_text,
            dialogue_state=dialogue_state,
            raw_llm_emotion=raw_llm_emotion,
            recent_turns=recent_turns,
            active_topic=active_topic,
        )
        event = self.selector.select(
            analysis=analysis,
            turn_id=turn_id,
            previous_emotion=self.current_emotion,
        )
        self._apply_event(event)
        return event

    def set_explicit_emotion(
        self,
        turn_id: int | str,
        primary: EmotionState | str,
        secondary: Optional[EmotionState | str] = None,
        intensity: float = 0.8,
    ) -> Optional[EmotionEvent]:
        """Directly transition to a specified emotion for a turn (e.g. proactive greeting or quiz reaction)."""
        str_turn, num_turn = format_turn_id(turn_id)
        if num_turn < self.latest_numeric_turn_id:
            return None

        prim_state = primary if isinstance(primary, EmotionState) else EmotionState.from_raw(primary)
        sec_state = (
            secondary
            if isinstance(secondary, EmotionState)
            else (EmotionState.from_raw(secondary) if secondary else None)
        )
        clamped_intensity = max(0.0, min(1.0, float(intensity)))

        event = EmotionEvent(
            turn_id=str_turn,
            numeric_turn_id=num_turn,
            primary=prim_state,
            secondary=sec_state,
            intensity=clamped_intensity,
            voice=_VOICE_CONFIG_MAP.get(prim_state, _VOICE_CONFIG_MAP[EmotionState.HAPPY]),
            avatar=_AVATAR_CONFIG_MAP.get(prim_state, _AVATAR_CONFIG_MAP[EmotionState.HAPPY]),
        )
        self._apply_event(event)
        return event

    def on_interruption(self, turn_id: Optional[int | str] = None) -> EmotionEvent:
        """Reset emotion to NEUTRAL/CALM immediately when user interrupts agent speech."""
        target_turn = turn_id if turn_id is not None else self.latest_numeric_turn_id
        str_turn, num_turn = format_turn_id(target_turn)
        if num_turn > self.latest_numeric_turn_id:
            self.latest_numeric_turn_id = num_turn

        event = EmotionEvent(
            turn_id=str_turn,
            numeric_turn_id=max(num_turn, self.latest_numeric_turn_id),
            primary=EmotionState.NEUTRAL,
            secondary=EmotionState.CALM,
            intensity=0.4,
            voice=_VOICE_CONFIG_MAP[EmotionState.NEUTRAL],
            avatar=_AVATAR_CONFIG_MAP[EmotionState.NEUTRAL],
        )
        self._apply_event(event)
        return event

    def reset_to_neutral(self) -> EmotionEvent:
        """Reset companion to a relaxed neutral idle state."""
        return self.on_interruption(self.latest_numeric_turn_id)

    def _apply_event(self, event: EmotionEvent) -> None:
        self.latest_numeric_turn_id = max(self.latest_numeric_turn_id, event.numeric_turn_id)
        self.current_emotion = event.primary
        self.secondary_emotion = event.secondary
        self.current_intensity = event.intensity
        self.last_event = event
        self.history.append(event)
        if len(self.history) > 30:
            self.history.pop(0)


class EmotionPublisher:
    """Publishes standardized emotion_event packets to LiveKit Room without redundant network spam."""

    def __init__(
        self,
        send_fn: Callable[[Any, Dict[str, Any]], Coroutine[Any, Any, None]],
    ) -> None:
        self._send_fn = send_fn
        self._last_published_signature: Optional[Tuple[str, str, Optional[str]]] = None

    async def publish(
        self,
        room: Any,
        event: Optional[EmotionEvent],
        dialogue_state: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Publish standardized v1 emotion_event and legacy emotion packet if changed."""
        if event is None or room is None:
            return False

        sig = (
            event.turn_id,
            event.primary.value,
            event.secondary.value if event.secondary else None,
        )
        if sig == self._last_published_signature:
            return False

        self._last_published_signature = sig

        # 1. Standardized v1 emotion_event packet
        payload = event.to_payload()
        if dialogue_state is not None:
            payload["dialogue_state"] = dialogue_state
        await self._send_fn(room, payload)

        # 2. Backward-compatible emotion packet for legacy listeners
        await self._send_fn(
            room,
            {
                "type": "emotion",
                "turn_id": event.turn_id,
                "emotion": event.primary.value,
                "secondary_emotion": event.secondary.value if event.secondary else None,
                "intensity": event.intensity,
                "speaking_style": event.voice.style,
                "avatar": event.avatar.to_dict(),
                "dialogue_state": dialogue_state,
            },
        )
        return True
