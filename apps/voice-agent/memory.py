"""Session Memory and Context Manager for TravelWise Voice AI Companion.

Responsibilities:
1. Maintain short-term conversation context (sliding window of recent turns).
2. Track active topics and extracted travel entities (destinations, duration, party, preferences).
3. Contextual pronoun and cue resolution for dependent queries (e.g. "ở đó có gì vui?").
4. Avoid asking repeated questions by tracking known slots and already-asked questions.
5. Zero-latency in-memory operation (< 0.2ms) with strictly bounded token usage.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set

logger = logging.getLogger("travelwise.memory")

_V_CAP = r"[A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴ][a-zà-ỹ0-9]*"
_PREFIX_PATTERN = re.compile(
    rf"(?i:\b(?:chùa|núi|đèo|bãi biển|bãi|vịnh|bán đảo|bảo tàng|cầu|chợ|lăng|tháp|khu du lịch|đảo|thác|hồ|phố cổ)\s+)({_V_CAP}(?:\s+{_V_CAP}){{0,2}})"
)
_CAP_PATTERN = re.compile(rf"\b({_V_CAP}(?:\s+{_V_CAP}){{1,3}})\b")
_IGNORED_ENTITIES = {
    "travelwise", "travelwise ai", "linh ai", "nam ai", "linh", "nam", "ai",
    "xin chào", "chào bạn", "cảm ơn", "tôi là", "bạn là", "mình là"
}

_CONTEXT_CUES = (
    "nó", "đó", "đấy", "ở đó", "ở đây", "chỗ này", "chỗ đó", "nơi đó", "chúng",
    "vé vào", "mấy giờ", "giá bao nhiêu", "còn gì", "đi thế nào",
    "ở đâu", "mở cửa", "gần không", "cách bao xa", "bao tiền", "bao nhiêu tiền",
    "đường đi", "cách nào", "phương tiện gì", "có gì", "ăn gì", "chơi gì"
)


@dataclass
class UserEntityMemory:
    """Structured representation of travel entities and preferences extracted in session."""

    destinations: List[str] = field(default_factory=list)
    duration_days: Optional[int] = None
    travel_party: Optional[str] = None  # e.g., 'người yêu', 'gia đình', 'bạn bè', 'một mình'
    budget_preference: Optional[str] = None  # e.g., 'tiết kiệm', 'sang chảnh', 'vừa phải'
    food_preferences: List[str] = field(default_factory=list)
    hotel_preference: Optional[str] = None  # e.g., 'gần biển', 'trung tâm', 'resort'
    visited_or_planned_places: List[str] = field(default_factory=list)

    def is_slot_filled(self, slot: str) -> bool:
        """Check if a specific travel criteria slot is already known."""
        if slot in ("destination", "destinations"):
            return len(self.destinations) > 0
        if slot in ("duration", "days", "duration_days"):
            return self.duration_days is not None
        if slot in ("party", "travel_party", "members"):
            return self.travel_party is not None
        if slot in ("budget", "budget_preference"):
            return self.budget_preference is not None
        if slot in ("food", "food_preferences"):
            return len(self.food_preferences) > 0
        if slot in ("hotel", "hotel_preference", "stay"):
            return self.hotel_preference is not None
        if slot in ("places", "visited_or_planned_places"):
            return len(self.visited_or_planned_places) > 0
        return False

    def to_summary_string(self) -> str:
        """Generate a concise, token-efficient summary string (< 40 tokens)."""
        parts = []
        if self.destinations:
            parts.append(f"Điểm đến: {', '.join(self.destinations)}")
        if self.duration_days:
            parts.append(f"Thời gian: {self.duration_days} ngày")
        if self.travel_party:
            parts.append(f"Đi cùng: {self.travel_party}")
        if self.budget_preference:
            parts.append(f"Ngân sách: {self.budget_preference}")
        if self.food_preferences:
            parts.append(f"Ẩm thực: {', '.join(self.food_preferences)}")
        if self.hotel_preference:
            parts.append(f"Chỗ ở: {self.hotel_preference}")
        return " | ".join(parts) if parts else ""


@dataclass
class TurnRecord:
    """Short-term turn memory record."""

    turn_id: int
    role: str  # 'user' | 'assistant'
    text: str
    timestamp: float = field(default_factory=time.perf_counter)
    topic: Optional[str] = None
    extracted_entities: List[str] = field(default_factory=list)


class SessionMemoryManager:
    """Manages short-term conversation context, topic transitions, and entity memory."""

    def __init__(self, max_turns: int = 10) -> None:
        self.max_turns = max_turns
        self.recent_turns: List[TurnRecord] = []
        self.active_topic: Optional[str] = None
        self.entities = UserEntityMemory()
        self.asked_questions: Set[str] = set()

    def add_user_turn(self, turn_id: int, text: str, timestamp: Optional[float] = None) -> TurnRecord:
        """Process user speech, extract entities, update topic, and record turn."""
        clean_text = (text or "").strip()
        ts = timestamp or time.perf_counter()

        extracted = self.extract_entities(clean_text)
        topic = self.infer_topic(clean_text)
        if topic:
            self.active_topic = topic

        self.update_entity_memory(clean_text, extracted)

        record = TurnRecord(
            turn_id=turn_id,
            role="user",
            text=clean_text,
            timestamp=ts,
            topic=topic or self.active_topic,
            extracted_entities=extracted,
        )
        self.recent_turns.append(record)
        if len(self.recent_turns) > self.max_turns:
            self.recent_turns.pop(0)

        logger.debug(
            "📝 [Memory] User turn %d recorded (topic=%s, entities=%s)",
            turn_id,
            record.topic,
            record.extracted_entities,
        )
        return record

    def add_assistant_turn(self, turn_id: int, text: str, timestamp: Optional[float] = None) -> TurnRecord:
        """Record assistant response and track questions asked to avoid repetition."""
        clean_text = (text or "").strip()
        ts = timestamp or time.perf_counter()

        # Track questions asked by AI to prevent repeated prompts
        self._record_asked_questions(clean_text)

        record = TurnRecord(
            turn_id=turn_id,
            role="assistant",
            text=clean_text,
            timestamp=ts,
            topic=self.active_topic,
            extracted_entities=[],
        )
        self.recent_turns.append(record)
        if len(self.recent_turns) > self.max_turns:
            self.recent_turns.pop(0)

        return record

    def extract_entities(self, text: str) -> List[str]:
        """Extract place names, landmarks, or key entities using fast regex heuristics."""
        results: List[str] = []
        if not text:
            return results

        for m in _PREFIX_PATTERN.finditer(text):
            cand = m.group(0).strip()
            if cand.lower() not in _IGNORED_ENTITIES and len(cand) >= 3 and cand not in results:
                results.append(cand)

        for m in _CAP_PATTERN.finditer(text):
            cand = m.group(1).strip()
            if cand.lower() not in _IGNORED_ENTITIES and len(cand) >= 3 and cand not in results:
                results.append(cand)

        return results

    def infer_topic(self, text: str) -> Optional[str]:
        """Infer conversational topic from text."""
        low = (text or "").lower()
        if any(w in low for w in ["khách sạn", "homestay", "resort", "nghỉ ở đâu", "chỗ ở", "thuê phòng"]):
            return "stay"
        if any(w in low for w in ["ăn", "món", "quán", "đói", "ẩm thực", "bánh xèo", "mì quảng", "hải sản", "cà phê"]):
            return "food"
        if any(w in low for w in ["lịch trình", "kế hoạch", "chuyến đi", "ngày", "tour", "mấy ngày"]):
            return "planning"
        if any(w in low for w in ["cầu", "biển", "chùa", "bà nà", "sơn trà", "ngũ hành sơn", "hội an", "cảnh đẹp", "sống ảo"]):
            return "attractions"
        return None

    def update_entity_memory(self, text: str, extracted_entities: List[str]) -> None:
        """Update structured profile memory from text patterns."""
        low = (text or "").lower()

        # 1. Number of days
        day_match = re.search(r"(\d+)\s*(?:ngày|ngay)", low)
        if day_match:
            try:
                self.entities.duration_days = int(day_match.group(1))
            except ValueError:
                pass

        # 2. Travel party
        if any(p in low for p in ["người yêu", "bạn gái", "bạn trai", "cặp đôi", "vợ chồng"]):
            self.entities.travel_party = "người yêu / cặp đôi"
        elif any(p in low for p in ["gia đình", "bố mẹ", "con cái", "nhà mình"]):
            self.entities.travel_party = "gia đình"
        elif any(p in low for p in ["bạn bè", "nhóm bạn", "hội bạn", "đồng nghiệp"]):
            self.entities.travel_party = "nhóm bạn"
        elif any(p in low for p in ["một mình", "1 mình", "độc hành", "solo"]):
            self.entities.travel_party = "một mình"

        # 3. Budget preference
        if any(b in low for b in ["tiết kiệm", "giá rẻ", "hạt dẻ", "bình dân"]):
            self.entities.budget_preference = "tiết kiệm"
        elif any(b in low for b in ["sang chảnh", "cao cấp", "5 sao", "resort xịn"]):
            self.entities.budget_preference = "sang chảnh"

        # 4. Food preferences
        for dish in ["hải sản", "bánh xèo", "mì quảng", "bún chả cá", "bánh tráng cuốn thịt heo", "cà phê muối", "chè sầu"]:
            if dish in low and dish not in self.entities.food_preferences:
                self.entities.food_preferences.append(dish)

        # 5. Hotel preferences
        if any(h in low for h in ["gần biển", "sát biển", "view biển"]):
            self.entities.hotel_preference = "sát biển"
        elif any(h in low for h in ["trung tâm", "gần phố", "gần chợ đêm"]):
            self.entities.hotel_preference = "trung tâm"

        # 6. Destinations & Places
        known_cities = ["đà nẵng", "hội an", "huế", "đà lạt", "nha trang", "phú quốc", "hà nội", "sài gòn", "quy nhơn", "sapa"]
        for city in known_cities:
            if city in low:
                capitalized = city.title()
                if capitalized not in self.entities.destinations:
                    self.entities.destinations.append(capitalized)

        for ent in extracted_entities:
            if ent not in self.entities.visited_or_planned_places:
                self.entities.visited_or_planned_places.append(ent)

    def _record_asked_questions(self, text: str) -> None:
        """Detect what questions or slots the AI has asked the user."""
        low = (text or "").lower()
        if any(w in low for w in ["mấy ngày", "mấy đêm", "dành ra bao nhiêu ngày"]):
            self.asked_questions.add("duration")
        if any(w in low for w in ["đi cùng ai", "với ai", "người yêu hay", "bạn bè hay"]):
            self.asked_questions.add("party")
        if any(w in low for w in ["khách sạn", "ở đâu", "chỗ ở", "sát biển hay"]):
            self.asked_questions.add("hotel")
        if any(w in low for w in ["ăn gì", "món gì", "hải sản hay"]):
            self.asked_questions.add("food")

    def has_asked_about(self, slot: str) -> bool:
        """Check if AI has already asked about this slot or if it's already filled."""
        if self.entities.is_slot_filled(slot):
            return True
        return slot in self.asked_questions

    def get_recent_entity(self) -> Optional[str]:
        """Get the most recently referenced entity or destination in conversation history."""
        # Check recent turns in reverse
        for record in reversed(self.recent_turns):
            if record.extracted_entities:
                return record.extracted_entities[0]

        # Fallback to known destinations
        if self.entities.destinations:
            return self.entities.destinations[-1]

        return None

    def resolve_contextual_query(self, query: str) -> str:
        """Contextualize questions with pronouns or dependent cues (e.g. 'ở đó có gì vui?')."""
        clean_q = (query or "").strip()
        if not clean_q:
            return ""

        lower_q = clean_q.lower()
        has_cue = any(cue in lower_q for cue in _CONTEXT_CUES)

        # If question already has >= 5 words and no contextual cues, it's standalone
        if not has_cue and len(clean_q.split()) >= 5:
            return clean_q

        recent_ent = self.get_recent_entity()
        if recent_ent and recent_ent.lower() not in lower_q:
            stitched = f"{recent_ent} {clean_q}"
            logger.info("🔗 [Contextual Query Stitched] '%s' -> '%s'", clean_q, stitched)
            return stitched

        return clean_q
