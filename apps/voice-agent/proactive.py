"""Proactive Dialogue Manager and Adaptive Silence Scheduling for TravelWise Companion.

Responsibilities:
1. Monitor conversational silence without polling external LLMs unnecessarily.
2. Context-aware follow-up prompt generation based on recent active topic.
3. Cooldown scheduling (>= 35s) and maximum consecutive nudges (<= 2) to prevent annoying the user.
4. Full support for pause/quiet mode ("chờ tí", "im lặng nào").
5. Instantaneous barge-in cancellation when user speaks during proactive nudges.
"""

from __future__ import annotations

from enum import Enum
import logging
import random
import re
import time
from typing import TYPE_CHECKING, Any, Dict, Optional, Tuple

if TYPE_CHECKING:
    from memory import SessionMemoryManager
    from quiz import QuizManager, QuizTurnOutput

logger = logging.getLogger("travelwise.proactive")


class ProactiveState(str, Enum):
    """Explicit state machine states for the Proactive Conversation Engine."""

    IDLE = "IDLE"
    MONITORING_SILENCE = "MONITORING_SILENCE"
    EVALUATING_CONTEXT = "EVALUATING_CONTEXT"
    PROACTIVE_SPEAKING = "PROACTIVE_SPEAKING"
    COOLDOWN = "COOLDOWN"
    PAUSED_MUTE = "PAUSED_MUTE"
    MAX_NUDGES_REACHED = "MAX_NUDGES_REACHED"


class ProactiveBehaviorType(str, Enum):
    """6 supported proactive companion behaviors."""

    PROACTIVE_GREETING = "proactive_greeting"
    CONVERSATION_LEADING = "conversation_leading"
    PLAYFUL_INTERACTION = "playful_interaction"
    SILENCE_AWARENESS = "silence_awareness"
    TRAVEL_TOPIC_SUGGESTIONS = "travel_topic_suggestions"
    CONTEXTUAL_FOLLOW_UP = "contextual_follow_up"


class ProactiveDialogueManager:
    """Generates lively, context-aware conversational follow-ups and nudges."""

    def __init__(
        self,
        persona_name: str = "Linh",
        memory_manager: Optional[Any] = None,
        quiz_manager: Optional[Any] = None,
    ) -> None:
        self.persona_name = persona_name
        self.memory_manager = memory_manager
        self.quiz_manager = quiz_manager
        self.last_topic: Optional[str] = None
        self._used_prompts: set[str] = set()

    def update_topic_from_text(self, text: str) -> None:
        """Infer and update current conversational topic from user speech."""
        low = (text or "").lower()
        if any(w in low for w in ["khách sạn", "homestay", "resort", "nghỉ ở đâu", "chỗ ở", "thuê phòng"]):
            self.last_topic = "stay"
        elif any(w in low for w in ["ăn", "món", "quán", "đói", "ẩm thực", "bánh xèo", "mì quảng", "hải sản", "cà phê"]):
            self.last_topic = "food"
        elif any(w in low for w in ["lịch trình", "kế hoạch", "chuyến đi", "ngày", "tour", "mấy ngày"]):
            self.last_topic = "planning"
        elif any(w in low for w in ["cầu", "biển", "chùa", "bà nà", "sơn trà", "ngũ hành sơn", "hội an", "cảnh đẹp", "sống ảo"]):
            self.last_topic = "attractions"

    def generate_follow_up(self) -> str:
        """Generate a witty, non-repetitive contextual follow-up prompt avoiding already-known slots."""
        persona = self.persona_name
        mem = self.memory_manager
        dest = mem.entities.destinations[-1] if (mem and getattr(mem, "entities", None) and mem.entities.destinations) else None
        dest_phrase = f"ở {dest} " if dest else "ở đây "

        if self.last_topic == "food":
            pool = [
                f"À mà nhắc món ngon, bạn đã thử bánh tráng cuốn thịt heo hai đầu da hay mì Quảng chuẩn vị {dest_phrase}chưa? Đi ăn là mê luôn đấy!",
                f"Nếu bụng đang biểu tình mà chưa biết ăn gì {dest_phrase.strip()}, {persona} có vài quán hải sản tươi rói vừa ngon vừa không lo bị chém nè, bạn muốn nghía qua thử không?",
                f"Tầm này mà làm một ly cà phê muối béo ngậy ngắm phố xá {dest_phrase}thì chuẩn bài luôn á, bạn có thích gu này không?",
            ]
        elif self.last_topic == "attractions":
            pool = [
                f"Bật mí nhỏ nè, nếu chiều nay bạn rảnh, ngắm hoàng hôn ở bán đảo Sơn Trà hoặc dạo biển Mỹ Khê lúc này chill cực kỳ luôn á!",
                f"Tối nay Cầu Rồng có thể có tiết mục phun lửa phun nước đấy nhé, bạn đã tính ghé xem thử chưa nè?",
                f"Ngoài mấy điểm nổi tiếng ra, bạn có thích khám phá mấy con hẻm cổ kính hay quán xá bí mật ít người biết không?",
            ]
        elif self.last_topic == "planning":
            pool = []
            if mem and getattr(mem, "entities", None) and mem.entities.duration_days:
                pool.append(
                    f"Vì bạn đã tính đi {mem.entities.duration_days} ngày rồi, {persona} có thể gợi ý thêm vài điểm vui chơi buổi tối cực thú vị đấy, bạn có muốn nghe thử không?"
                )
            else:
                pool.append(
                    f"Để chuyến đi vừa vặn và không bị mệt, bạn dự định dành ra mấy ngày nè? {persona} lên lịch trình từ sáng tới tối cho bạn luôn nghen!"
                )

            if mem and getattr(mem, "entities", None) and mem.entities.travel_party:
                pool.append(
                    f"Đi cùng {mem.entities.travel_party} thì vui hết nấc rồi, bạn muốn {persona} gợi ý điểm check-in sống ảo hay quán ăn view đẹp nè?"
                )
            else:
                pool.append(
                    f"Chuyến này bạn đi cùng người yêu, bạn bè hay đi chill một mình thế? Nói nhỏ để mình chọn điểm đến chuẩn gu nhất cho bạn nha!"
                )
        elif self.last_topic == "stay":
            pool = [
                f"Về chỗ ở {dest_phrase}bạn thích khách sạn ngay sát biển để sáng dậy ngắm bình minh, hay thích ở trung tâm phố gần chợ đêm cho tiện ăn uống nè?",
            ]
        else:
            loc_hint = f"khám phá {dest}" if dest else "vi vu đâu"
            pool = [
                f"Bạn đang mải ngắm cảnh hay đang phân vân đi đâu nè? Cứ nói với {persona}, mình gợi ý điểm bao xịn cho bạn nha!",
                f"Đang rảnh rỗi thế này, chúng mình cùng lên kèo săn đồ ăn vặt chợ đêm đi, bạn chịu không nè?",
                f"Hôm nay trời đẹp lắm đó, bạn đã có kế hoạch {loc_hint} chưa, hay muốn {persona} gợi ý vài chỗ chill chill nè?",
            ]

        # Select prompt that hasn't been used yet in this session
        available = [p for p in pool if p not in self._used_prompts]
        if not available:
            self._used_prompts.clear()
            available = pool

        chosen = random.choice(available)
        self._used_prompts.add(chosen)
        return chosen

    def select_proactive_behavior(self) -> Tuple[ProactiveBehaviorType, str, str]:
        """Select the optimal proactive behavior, message, and companion emotion.

        Returns:
            (behavior_type, spoken_message, target_emotion)
        """
        mem = self.memory_manager
        has_turns = bool(mem and getattr(mem, "recent_turns", None))
        has_dest = bool(mem and getattr(mem, "entities", None) and mem.entities.destinations)

        if self.last_topic in ("food", "attractions"):
            behavior = ProactiveBehaviorType.PLAYFUL_INTERACTION
            emotion = "playful"
        elif self.last_topic == "planning":
            behavior = ProactiveBehaviorType.CONVERSATION_LEADING
            emotion = "excited"
        elif has_dest:
            behavior = ProactiveBehaviorType.CONTEXTUAL_FOLLOW_UP
            emotion = "curious"
        elif has_turns:
            behavior = ProactiveBehaviorType.TRAVEL_TOPIC_SUGGESTIONS
            emotion = "curious"
        else:
            behavior = ProactiveBehaviorType.SILENCE_AWARENESS
            emotion = "happy"

        return behavior, self.generate_follow_up(), emotion

    def maybe_generate_quiz_invitation(
        self,
        turn_id: int = 1,
        is_paused: bool = False,
        is_planning_active: bool = False,
        is_serious_context: bool = False,
        current_ts: Optional[float] = None,
    ) -> Optional[Any]:
        """Coordinate with QuizManager to create a proactive quiz invitation when appropriate."""
        if self.quiz_manager is None:
            return None
        if not self.quiz_manager.can_proactively_invite(
            current_ts=current_ts,
            is_paused=is_paused,
            is_planning_active=is_planning_active,
            is_serious_context=is_serious_context,
        ):
            return None

        mem = self.memory_manager
        dest = (
            mem.entities.destinations[-1]
            if (mem and getattr(mem, "entities", None) and mem.entities.destinations)
            else None
        )
        return self.quiz_manager.create_proactive_invitation(
            turn_id=turn_id,
            destination=dest,
            topic=self.last_topic,
            current_ts=current_ts,
        )


class AdaptiveSilenceManager:
    """Tracks conversation silence and coordinates proactive nudges safely.

    Rules:
    - Triggers only when session is in 'ready' state for >= silence_threshold_seconds.
    - Strictly enforces cooldown_seconds between consecutive proactive prompts.
    - Limits consecutive nudges to max_nudges (default 2) if user remains completely quiet.
    - Zero cost: Never calls LLM in a polling loop.
    - Completely suspended in paused/quiet mode.
    """

    def __init__(
        self,
        silence_threshold_seconds: float = 10.0,
        cooldown_seconds: float = 35.0,
        max_consecutive_nudges: int = 2,
    ) -> None:
        self.silence_threshold = silence_threshold_seconds
        self.cooldown = cooldown_seconds
        self.max_nudges = max_consecutive_nudges

        self.last_activity_ts: float = time.perf_counter()
        self.last_proactive_ts: float = 0.0
        self.consecutive_nudges: int = 0
        self.is_paused: bool = False
        self.is_agent_active: bool = False
        self._state: ProactiveState = ProactiveState.MONITORING_SILENCE

    @property
    def state(self) -> ProactiveState:
        """Compute current explicit state machine state."""
        if self.is_paused:
            return ProactiveState.PAUSED_MUTE
        if self.is_agent_active:
            return self._state if self._state == ProactiveState.PROACTIVE_SPEAKING else ProactiveState.IDLE
        if self.consecutive_nudges >= self.max_nudges:
            return ProactiveState.MAX_NUDGES_REACHED
        now = time.perf_counter()
        if self.last_proactive_ts > 0.0 and (now - self.last_proactive_ts) < self.cooldown:
            return ProactiveState.COOLDOWN
        return ProactiveState.MONITORING_SILENCE

    def on_user_speech_detected(self) -> None:
        """Reset silence timer and consecutive nudge counter whenever user speaks."""
        self.last_activity_ts = time.perf_counter()
        self.consecutive_nudges = 0
        self.is_paused = False
        self._state = ProactiveState.MONITORING_SILENCE

    def on_agent_speech_started(self, is_proactive: bool = False) -> None:
        """Record that agent is currently speaking."""
        self.is_agent_active = True
        self._state = ProactiveState.PROACTIVE_SPEAKING if is_proactive else ProactiveState.IDLE

    def on_agent_speech_completed(self) -> None:
        """Record agent speech completion and start silence counting from this moment."""
        self.is_agent_active = False
        self.last_activity_ts = time.perf_counter()
        self._state = ProactiveState.COOLDOWN if self.consecutive_nudges > 0 else ProactiveState.MONITORING_SILENCE

    def set_paused(self, paused: bool) -> None:
        """Put silence manager into pause/quiet mode (e.g. user said 'chờ tí')."""
        self.is_paused = paused
        self._state = ProactiveState.PAUSED_MUTE if paused else ProactiveState.MONITORING_SILENCE
        if paused:
            logger.info("⏸️ [Silence Manager] Kích hoạt chế độ im lặng theo yêu cầu người dùng.")

    def should_trigger_nudge(self, current_ts: Optional[float] = None) -> bool:
        """Check whether conditions for a proactive follow-up are met."""
        now = current_ts or time.perf_counter()

        # 1. Suspended if quiet mode or agent is actively thinking/speaking
        if self.is_paused or self.is_agent_active:
            return False

        # 2. Suspended if max consecutive nudges reached without user response
        if self.consecutive_nudges >= self.max_nudges:
            return False

        # 3. Check cooldown since last proactive speech
        if (now - self.last_proactive_ts) < self.cooldown:
            return False

        # 4. Check silence duration since last activity
        silence_duration = now - self.last_activity_ts
        if silence_duration >= self.silence_threshold:
            return True

        return False

    def record_nudge_triggered(self, current_ts: Optional[float] = None) -> None:
        """Mark proactive nudge triggered."""
        now = current_ts or time.perf_counter()
        self.last_proactive_ts = now
        self.last_activity_ts = now
        self.consecutive_nudges += 1
        logger.info(
            "🔔 [Proactive Nudge Triggered] Lần chủ động thứ %d/%d (cooldown=%.1fs)",
            self.consecutive_nudges,
            self.max_nudges,
            self.cooldown,
        )
