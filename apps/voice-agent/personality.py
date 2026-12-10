"""Personality Engine for TravelWise Proactive AI Companion.

Manages:
1. Stable Playful companion persona (Linh AI / Nam AI).
2. Humor gating: enables witty banter for casual, food & discovery; gates humor for emergency/safety.
3. Anti-robotic filtering: prevents corporate customer-service clichés and repetitive patterns.
4. Speaking style and expressive state adaptation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re
from typing import Dict, List, Optional, Tuple


class CompanionTone(str, Enum):
    PLAYFUL_WITTY = "playful_witty"
    WARM_FRIENDLY = "warm_friendly"
    GENTLE_EMPATHETIC = "gentle_empathetic"
    STORYTELLING = "storytelling"
    CLEAR_SERIOUS = "clear_serious"


_SERIOUS_PATTERNS = (
    "cấp cứu", "bệnh viện", "tai nạn", "công an", "mất đồ", "mất hộ chiếu",
    "bị thương", "khẩn cấp", "cứu tôi", "nguy hiểm", "cháy", "chặt chém lừa đảo",
)

_TIRED_OR_LAZY_PATTERNS = (
    "mệt", "buồn ngủ", "lười", "ngủ nướng", "chân mỏi", "đuối", "lười đi",
    "muốn nghỉ", "mưa to", "trời mưa",
)

_FOOD_OR_BANTER_PATTERNS = (
    "ăn gì", "đói", "ngon", "thèm", "ăn sập", "quán ngon", "bánh xèo", "hải sản",
    "cà phê", "chill", "vui", "hài", "trêu", "chém gió", "sống ảo",
)

_PAUSE_PATTERNS = (
    "chờ tí", "đợi tí", "khoan đã", "im lặng", "đợi một chút", "khoan", "chờ chút",
    "im nào", "đừng nói nữa",
)

_ROBOTIC_CLICHES = [
    r"^(?:dạ\s+)?tôi có thể giúp gì(?: cho bạn)?(?: hôm nay)?[!?:,.]*\s*",
    r"^(?:dạ\s+)?dưới đây là danh sách[!?:,.]*\s*",
    r"^(?:dạ\s+)?tôi đã ghi nhận(?: thông tin)?[!?:,.]*\s*",
    r"^(?:dạ\s+)?rất vui được hỗ trợ(?: bạn)?[!?:,.]*\s*",
    r"^với tư cách là một trợ lý ảo[!?:,.]*\s*",
]


@dataclass
class PersonalityConfig:
    """Configurable personality parameters for TravelWise companion."""

    speaker_id: str = "DaNang-Nu-1-BL"
    tone: CompanionTone = CompanionTone.PLAYFUL_WITTY
    humor_level: float = 0.8
    warmth_level: float = 0.9
    expressiveness: str = "lively"
    allow_playful_teasing: bool = True
    banned_robotic_prefixes: List[str] = field(default_factory=lambda: [
        "tôi có thể giúp gì",
        "dưới đây là danh sách",
        "tôi đã ghi nhận",
        "rất vui được phục vụ",
    ])


class PersonalityEngine:
    """Core personality, style adaptation, and conversational anti-cliché engine."""

    def __init__(self, config: Optional[PersonalityConfig] = None) -> None:
        self.config = config or PersonalityConfig()

    @property
    def persona_name(self) -> str:
        is_male = "-nam-" in (self.config.speaker_id or "").lower()
        return "Nam" if is_male else "Linh"

    @property
    def full_persona_name(self) -> str:
        return f"{self.persona_name} AI"

    def get_tone(self) -> CompanionTone:
        return self.config.tone

    def evaluate_context(self, user_text: str) -> Tuple[CompanionTone, bool, Optional[str]]:
        """Evaluate user utterance to select tone, whether humor is allowed, and pause cues.

        Returns:
            (CompanionTone, humor_allowed: bool, special_reaction_hint: Optional[str])
        """
        clean = (user_text or "").strip().lower()

        # 1. User asks for pause or silence -> respect immediately
        if any(p in clean for p in _PAUSE_PATTERNS):
            return CompanionTone.WARM_FRIENDLY, False, "pause_acknowledged"

        # 2. Serious emergency or medical safety -> Zero humor, maximum clarity
        if any(p in clean for p in _SERIOUS_PATTERNS):
            return CompanionTone.CLEAR_SERIOUS, False, None

        # 3. User is exhausted, lazy, or raining -> Empathetic companionship, supportive banter
        if any(p in clean for p in _TIRED_OR_LAZY_PATTERNS):
            return CompanionTone.GENTLE_EMPATHETIC, True, "empathy_chill"

        # 4. Food, coffee, party, or casual banter -> Peak playful wit
        if any(p in clean for p in _FOOD_OR_BANTER_PATTERNS):
            return CompanionTone.PLAYFUL_WITTY, True, "food_or_banter"

        # Default playful and warm companion
        return CompanionTone.PLAYFUL_WITTY, True, None

    def sanitize_companion_speech(self, text: str) -> str:
        """Strip robotic clichés and normalize speech flow for natural delivery."""
        if not text:
            return ""

        cleaned = text.strip()
        for pat in _ROBOTIC_CLICHES:
            cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()

        # Remove repetitive formal salutations if at start of in-flight turn
        cleaned = re.sub(r"^(?:dạ\s+)?(?:xin\s+)?chào\s+(?:bạn|quý\s+khách)[!,.]*\s*", "", cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

    def shape_emotion_aware_speech(
        self,
        text: str,
        emotion: str = "playful",
        recent_assistant_texts: Optional[List[str]] = None,
    ) -> str:
        """Shape generated speech for natural emotional delivery and eliminate repeated openers across turns."""
        cleaned = self.sanitize_companion_speech(text)
        if not cleaned:
            return ""

        # Prevent repeating the exact same emotional interjection opener used in the previous turn
        if recent_assistant_texts:
            last_ai = (recent_assistant_texts[-1] or "").strip()
            opener_match = re.match(
                r"^(ủa|ôi|khoan|thật luôn á|trời ơi|á chà|nghe có vẻ|vậy chúng ta)[,!.\s]+",
                cleaned,
                flags=re.IGNORECASE,
            )
            if opener_match:
                opener_word = opener_match.group(1).lower()
                if last_ai.lower().startswith(opener_word):
                    cleaned = cleaned[opener_match.end() :].strip()
                    if cleaned:
                        cleaned = cleaned[0].upper() + cleaned[1:]

        # If emotion is empathetic/sad/concerned, strip any accidentally appended generic sales/support question
        if emotion.lower() in ("empathetic", "sad", "concerned"):
            cleaned = re.sub(
                r"\s*(?:bạn có cần mình giúp gì thêm không|tôi có thể hỗ trợ gì nữa không)[?.!]*$",
                "",
                cleaned,
                flags=re.IGNORECASE,
            ).strip()

        return cleaned

    @staticmethod
    def get_prosodic_tts_speed(base_speed: str, emotion: str) -> str:
        """Calculate subtle TTS speed adjustment to match emotional prosody."""
        try:
            spd = float(base_speed)
        except (TypeError, ValueError):
            spd = 1.0

        emo = (emotion or "happy").lower()
        if emo in ("excited", "surprised"):
            adjusted = min(1.35, spd * 1.05)
        elif emo in ("empathetic", "sad", "calm"):
            adjusted = max(0.85, spd * 0.94)
        elif emo == "concerned":
            adjusted = max(0.90, spd * 0.96)
        else:
            adjusted = spd
        return f"{adjusted:.2f}".rstrip("0").rstrip(".")

    def get_quick_pause_response(self) -> str:
        """Playful quick response when user tells agent to wait or be quiet."""
        options = [
            f"Dạ rồi nè, {self.persona_name} khóa môi ngay đây! Khi nào xong bạn cứ ới mình nhen.",
            f"Oke bạn iu, mình giữ im lặng đây. Cần gì bạn cứ gọi mình nhé!",
            f"Hiểu ý liền nè! Mình đợi bạn ở đây nha.",
        ]
        import random
        return random.choice(options)
