"""
Proactive Dialogue Manager, Personality Engine, Humor Strategy, and Emotion Inference for TravelWise.

Implements:
1. 6 Conversational Modes (Discovery, Trip Planning, Food Discovery, Accommodation, Travel Companion, Casual Conversation).
2. Fast Incremental Context & Slot Tracker (<1ms) merging real-time turn signals with persisted TripPlanningContext.
3. Proactive Dialogue Policy: determines conversation stage, user goal, missing information, and the single highest-priority next action/question without repeating known slots.
4. Personality & Humor Engine: Lingopanda-inspired natural tour guide persona (Linh AI / Nam AI) with context-aware humor, storytelling, and empathy gating.
5. Emotion & Speaking Style Classifier: maps user intent and AI response to 9 expressive states (happy, excited, curious, surprised, calm, empathetic, serious, playful, storytelling) without leaking metadata into TTS audio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import re
from typing import Any, Dict, List, Optional, Sequence

from app.rag.chain import extract_entities_from_text


class ConversationMode(str, Enum):
    DISCOVERY = "discovery"
    TRIP_PLANNING = "trip_planning"
    FOOD_DISCOVERY = "food_discovery"
    ACCOMMODATION = "accommodation"
    TRAVEL_COMPANION = "travel_companion"
    CASUAL_CONVERSATION = "casual_conversation"


class ConversationStage(str, Enum):
    GREETING_WARMUP = "greeting_warmup"
    EXPLORING_INTERESTS = "exploring_interests"
    COLLECT_PREFERENCES = "collect_preferences"
    RECOMMENDING = "recommending"
    READY_TO_ACTION = "ready_to_action"
    COMPANION_SUPPORT = "companion_support"


class EmotionType(str, Enum):
    NEUTRAL = "neutral"
    HAPPY = "happy"
    EXCITED = "excited"
    CURIOUS = "curious"
    SURPRISED = "surprised"
    CALM = "calm"
    EMPATHETIC = "empathetic"
    SAD = "sad"
    CONCERNED = "concerned"
    SERIOUS = "serious"
    PLAYFUL = "playful"
    STORYTELLING = "storytelling"


class SpeakingStyle(str, Enum):
    ENTHUSIASTIC = "enthusiastic"
    WARM_FRIENDLY = "warm_friendly"
    PLAYFUL_WITTY = "playful_witty"
    GENTLE_EMPATHETIC = "gentle_empathetic"
    NARRATIVE = "narrative"
    CLEAR_HELPFUL = "clear_helpful"


@dataclass
class DialogueState:
    conversation_mode: str = ConversationMode.CASUAL_CONVERSATION.value
    current_stage: str = ConversationStage.GREETING_WARMUP.value
    user_goal: str = "casual_chat"
    collected_information: Dict[str, Any] = field(default_factory=dict)
    missing_information: List[str] = field(default_factory=list)
    next_action: str = "engage_and_discover"
    next_question_hint: str = ""
    emotion: str = EmotionType.HAPPY.value
    speaking_style: str = SpeakingStyle.WARM_FRIENDLY.value
    humor_allowed: bool = True
    persona_name: str = "Linh"
    user_emotional_state: str = "neutral"
    user_engagement_level: str = "medium"
    nlg_guidance: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_mode": self.conversation_mode,
            "current_stage": self.current_stage,
            "user_goal": self.user_goal,
            "collected_information": self.collected_information,
            "missing_information": self.missing_information,
            "next_action": self.next_action,
            "next_question_hint": self.next_question_hint,
            "emotion": self.emotion,
            "speaking_style": self.speaking_style,
            "user_emotional_state": self.user_emotional_state,
            "user_engagement_level": self.user_engagement_level,
            "nlg_guidance": self.nlg_guidance,
        }


# ---------------------------------------------------------------------------
# Keyword & Pattern Dictionaries for Sub-Millisecond Classification
# ---------------------------------------------------------------------------
_FOOD_KEYWORDS = (
    "ăn gì", "món gì", "đặc sản", "quán ăn", "nhà hàng", "hải sản", "bánh tráng",
    "mì quảng", "bún chả cá", "bánh xèo", "cà phê", "cafe", "quán nước", "ăn sáng",
    "ăn trưa", "ăn tối", "ăn đêm", "đói", "ẩm thực", "quán ngon", "chợ đêm",
)

_ACCOMMODATION_KEYWORDS = (
    "khách sạn", "homestay", "resort", "nhà nghỉ", "villa", "chỗ ở", "lưu trú",
    "đặt phòng", "nghỉ ở đâu", "ở khu nào", "view biển", "gần biển", "phòng nghỉ",
)

_COMPANION_EMPATHY_KEYWORDS = (
    "mệt", "đau chân", "buồn ngủ", "ngủ nướng", "dậy trễ", "dậy muộn", "mưa",
    "bão", "nắng gắt", "nóng quá", "lạc đường", "xa quá", "ngại đi", "say xe",
    "không khỏe", "chán", "đổi ý", "buồn", "thất vọng", "cô đơn", "tủi thân",
    "hủy chuyến", "không vui", "áp lực", "stress", "tệ quá",
)

_PLAYFUL_TEASING_CUES = (
    "chưa ăn", "chưa thử", "chưa từng", "chưa đi", "sợ béo", "ăn kiêng",
    "nhịn ăn", "chỉ ở khách sạn", "không ra ngoài",
)

_CALM_REASSURANCE_CUES = (
    "từ từ", "thong thả", "không vội", "bình tĩnh", "lo lắng", "bối rối",
    "rối quá", "chưa biết bắt đầu", "nhiều thứ quá",
)

_SERIOUS_KEYWORDS = (
    "cấp cứu", "bệnh viện", "công an", "mất đồ", "mất ví", "lừa đảo", "nguy hiểm",
    "tai nạn", "khẩn cấp", "thuốc",
)

_STORYTELLING_KEYWORDS = (
    "lịch sử", "sự tích", "truyền thuyết", "nguồn gốc", "văn hóa", "kể chuyện",
    "bí mật", "thú vị về", "tại sao gọi là", "ý nghĩa",
)

_PLANNING_ACTION_KEYWORDS = (
    "lịch trình", "kế hoạch", "lên lịch", "tạo lịch", "lập lịch", "đi mấy ngày",
    "2 ngày", "3 ngày", "4 ngày", "5 ngày", "1 ngày", "chuyến đi", "ngân sách",
    "kinh phí", "triệu", "chi phí", "sửa lịch", "lưu lịch",
)

_INTEREST_TAGS: Dict[str, List[str]] = {
    "beach": ["biển", "bãi biển", "tắm biển", "mỹ khê", "bán đảo", "lặn ngắm san hô"],
    "food": ["ăn uống", "ẩm thực", "hải sản", "đặc sản", "quán ngon", "ăn vặt", "chợ"],
    "culture": ["chùa", "bảo tàng", "văn hóa", "lịch sử", "phố cổ", "tâm linh", "di tích"],
    "nature": ["núi", "rừng", "thác", "sơn trà", "bà nà", "đèo", "cảnh đẹp", "bình minh", "hoàng hôn"],
    "cafe_chill": ["cà phê", "cafe", "chill", "sống ảo", "check-in", "check in", "ngắm cảnh"],
    "nightlife": ["buổi tối", "về đêm", "cầu rồng", "du thuyền", "bar", "pub", "chợ đêm"],
    "relax": ["nghỉ dưỡng", "spa", "massage", "resort", "yên tĩnh", "thư giãn"],
}


class DialogueManager:
    """Proactive Conversational AI Architect & Dialogue State Controller."""

    @classmethod
    def analyze_turn(
        cls,
        user_message: str,
        chat_history: Optional[Sequence[Any]] = None,
        existing_planning_context: Optional[Any] = None,
        speaker_id: Optional[str] = None,
    ) -> DialogueState:
        """Analyze the current user turn, merge with multi-turn memory, and determine
        the proactive dialogue strategy, emotion, and next action in <1ms.
        """
        clean_msg = (user_message or "").strip()
        lower_msg = clean_msg.lower()

        # Determine persona name from speaker_id or default to Linh
        persona_name = "Nam" if (speaker_id and "-nam-" in speaker_id.lower()) else "Linh"

        # 1. Extract & Merge Collected Information across history + current turn
        collected = cls._extract_collected_info(
            clean_msg=clean_msg,
            chat_history=chat_history,
            existing_ctx=existing_planning_context,
        )

        # 2. Determine Missing Information for Trip Planning
        missing = cls._compute_missing_info(collected)

        # 3. Classify Conversation Mode & User Goal
        mode, user_goal = cls._classify_mode_and_goal(lower_msg, collected)

        # 4. Determine Emotion, Speaking Style & Humor Gating
        emotion, style, humor_allowed = cls._classify_emotion_and_style(
            lower_msg=lower_msg,
            mode=mode,
            collected=collected,
        )

        # 5. Determine Conversation Stage & Next Best Action / Follow-up Question
        stage, next_action, next_question_hint = cls._determine_stage_and_next_action(
            lower_msg=lower_msg,
            mode=mode,
            collected=collected,
            missing=missing,
            chat_history=chat_history,
        )

        # 6. Evaluate User Affect, Engagement Level & Emotion-Aware NLG Guidance
        user_affect, engagement = cls._evaluate_user_affect_and_engagement(
            lower_msg=lower_msg,
            chat_history=chat_history,
        )
        nlg_guidance = cls.build_emotion_nlg_guidance(
            emotion=emotion.value,
            persona_name=persona_name,
            user_emotional_state=user_affect,
            chat_history=chat_history,
        )

        return DialogueState(
            conversation_mode=mode.value,
            current_stage=stage.value,
            user_goal=user_goal,
            collected_information=collected,
            missing_information=missing,
            next_action=next_action,
            next_question_hint=next_question_hint,
            emotion=emotion.value,
            speaking_style=style.value,
            humor_allowed=humor_allowed,
            persona_name=persona_name,
            user_emotional_state=user_affect,
            user_engagement_level=engagement,
            nlg_guidance=nlg_guidance,
        )

    @classmethod
    def _extract_collected_info(
        cls,
        clean_msg: str,
        chat_history: Optional[Sequence[Any]],
        existing_ctx: Optional[Any],
    ) -> Dict[str, Any]:
        """Combine persisted TripPlanningContext with fast real-time regex slot extraction
        from recent messages and the current turn so AI never re-asks already provided data.
        """
        info: Dict[str, Any] = {
            "destination": None,
            "duration": None,
            "budget": None,
            "interests": [],
            "companions": None,
            "travel_date": None,
            "accommodation_pref": None,
        }

        # A. Load from persisted TripPlanningContext if available
        if existing_ctx is not None:
            try:
                ctx_dict = (
                    existing_ctx
                    if isinstance(existing_ctx, dict)
                    else existing_ctx.model_dump()
                )
                trip = ctx_dict.get("trip") or {}
                dest = trip.get("destination") or {}
                dates = trip.get("dates") or {}
                travelers = trip.get("travelers") or {}
                budget = ctx_dict.get("budget") or {}
                prefs = ctx_dict.get("preferences") or {}

                if dest.get("city"):
                    info["destination"] = dest["city"]
                if dates.get("duration_days"):
                    info["duration"] = dates["duration_days"]
                if dates.get("start_date"):
                    info["travel_date"] = dates["start_date"]
                if budget.get("total"):
                    info["budget"] = budget["total"]
                if prefs.get("interests"):
                    info["interests"] = list(prefs["interests"])
                group_type = travelers.get("group_type")
                adults = travelers.get("adults")
                if group_type and group_type != "UNKNOWN":
                    info["companions"] = group_type
                elif adults:
                    info["companions"] = f"{adults} người"
            except Exception:
                pass

        # B. Scan recent conversation history + current message for incremental slot updates
        texts_to_scan: List[str] = []
        if chat_history:
            for msg in list(chat_history)[-6:]:
                content = getattr(msg, "content", None)
                if isinstance(content, str) and content.strip():
                    texts_to_scan.append(content)
        if clean_msg:
            texts_to_scan.append(clean_msg)

        interests_set = set(info["interests"])

        for text in texts_to_scan:
            low = text.lower()

            # 1. Destination extraction
            entities = extract_entities_from_text(text)
            if entities:
                # Prefer major city if present, or latest specific landmark/city
                for ent in entities:
                    if ent in ("Đà Nẵng", "Hội An", "Huế"):
                        info["destination"] = ent
                        break
                if not info["destination"]:
                    info["destination"] = entities[0]

            # 2. Duration extraction (e.g., "3 ngày", "2 ngày 1 đêm", "4 hôm")
            dur_match = re.search(r"\b(\d{1,2})\s*(?:ngày|ngay|hôm|hom)\b", low)
            if dur_match:
                days = int(dur_match.group(1))
                if 1 <= days <= 30:
                    info["duration"] = days
            elif "cuối tuần" in low and not info["duration"]:
                info["duration"] = 2

            # 3. Budget extraction (e.g., "5 triệu", "3tr", "500k", "tiết kiệm", "sang chảnh")
            budget_match = re.search(
                r"\b(\d+(?:[.,]\d+)?)\s*(triệu|tr|củ|k|nghìn|ngàn)\b", low
            )
            if budget_match:
                val_str = budget_match.group(1).replace(",", ".")
                unit = budget_match.group(2)
                try:
                    val = float(val_str)
                    if unit in ("triệu", "tr", "củ"):
                        info["budget"] = int(val * 1_000_000)
                    else:
                        info["budget"] = int(val * 1_000)
                except ValueError:
                    pass
            elif any(w in low for w in ("tiết kiệm", "bình dân", "sinh viên", "giá rẻ")):
                info["budget"] = "tiết kiệm"
            elif any(w in low for w in ("thoải mái", "cao cấp", "sang chảnh", "luxury", "5 sao")):
                info["budget"] = "cao cấp"

            # 4. Companions extraction
            if any(w in low for w in ("một mình", "1 mình", "solo", "độc hành")):
                info["companions"] = "đi một mình"
            elif any(w in low for w in ("người yêu", "bạn gái", "bạn trai", "vợ chồng", "cặp đôi", "2 người", "hai người")):
                info["companions"] = "cặp đôi / 2 người"
            elif any(w in low for w in ("gia đình", "bố mẹ", "ba mẹ", "con nhỏ", "trẻ em", "ông bà")):
                info["companions"] = "gia đình"
            elif any(w in low for w in ("nhóm bạn", "hội bạn", "bạn bè", "đồng nghiệp", "team")):
                info["companions"] = "nhóm bạn"
            else:
                pax_match = re.search(r"\b(\d{1,2})\s*(?:người|ng|khách|pax)\b", low)
                if pax_match:
                    info["companions"] = f"{pax_match.group(1)} người"

            # 5. Travel Date extraction
            date_match = re.search(
                r"\b(ngày mai|tuần sau|cuối tuần này|tháng sau|tháng\s*\d{1,2}|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\b",
                low,
            )
            if date_match:
                info["travel_date"] = date_match.group(1)

            # 6. Interests extraction
            for tag, kw_list in _INTEREST_TAGS.items():
                if any(kw in low for kw in kw_list):
                    interests_set.add(tag)

            # 7. Accommodation preference
            for acc in ("resort", "homestay", "khách sạn", "villa"):
                if acc in low:
                    info["accommodation_pref"] = acc

        info["interests"] = sorted(list(interests_set))
        return info

    @classmethod
    def _compute_missing_info(cls, collected: Dict[str, Any]) -> List[str]:
        """Return ordered list of missing information slots by priority."""
        missing: List[str] = []
        if not collected.get("destination"):
            missing.append("destination")
        if not collected.get("duration"):
            missing.append("duration")
        if not collected.get("interests"):
            missing.append("interests")
        if not collected.get("companions"):
            missing.append("companions")
        if not collected.get("budget"):
            missing.append("budget")
        if not collected.get("travel_date"):
            missing.append("travel_date")
        return missing

    @classmethod
    def _classify_mode_and_goal(
        cls,
        lower_msg: str,
        collected: Dict[str, Any],
        chat_history: Optional[Sequence[Any]] = None,
    ) -> tuple[ConversationMode, str]:
        """Classify user utterance into one of the 6 Conversational Modes and identify user_goal."""
        # 1. Travel Companion Mode (tired, rain, sleep in, real-time adjustment)
        if any(kw in lower_msg for kw in _COMPANION_EMPATHY_KEYWORDS):
            return ConversationMode.TRAVEL_COMPANION, "adjust_pace_or_weather"

        # 2. Explicit Trip Planning Mode commands
        if any(kw in lower_msg for kw in _PLANNING_ACTION_KEYWORDS):
            if any(w in lower_msg for w in ("sửa", "đổi", "thêm", "bỏ", "xóa", "dời")):
                return ConversationMode.TRIP_PLANNING, "modify_trip"
            if any(w in lower_msg for w in ("lưu", "save")):
                return ConversationMode.TRIP_PLANNING, "save_trip"
            return ConversationMode.TRIP_PLANNING, "create_trip"

        if any(p in lower_msg for p in ("muốn đi", "định đi", "sắp đi", "tư vấn chuyến đi")):
            return ConversationMode.TRIP_PLANNING, "create_trip"

        # If the user is answering an interest/preference question during an active trip planning flow
        # (e.g. "Mình thích tắm biển Mỹ Khê và ăn hải sản" without asking a standalone food inquiry like "ăn gì/quán nào")
        is_direct_food_inquiry = any(
            q in lower_msg
            for q in ("ăn gì", "món gì", "quán nào", "quán ăn", "nhà hàng", "ở đâu ngon", "ăn ở đâu")
        )
        if (
            collected.get("destination")
            and collected.get("duration")
            and not is_direct_food_inquiry
            and any(p in lower_msg for p in ("mình thích", "tôi thích", "thích đi", "thích tắm", "ưa thích", "muốn ghé"))
        ):
            return ConversationMode.TRIP_PLANNING, "create_trip"

        # 3. Food Discovery Mode
        if any(kw in lower_msg for kw in _FOOD_KEYWORDS):
            return ConversationMode.FOOD_DISCOVERY, "discover_local_food"

        # 4. Accommodation Mode
        if any(kw in lower_msg for kw in _ACCOMMODATION_KEYWORDS):
            return ConversationMode.ACCOMMODATION, "find_accommodation"

        # 5. Discovery Mode (asking about landmarks, stories, legends, opening hours, tickets, beaches)
        if (
            extract_entities_from_text(lower_msg)
            or any(kw in lower_msg for kw in _STORYTELLING_KEYWORDS)
            or any(
                kw in lower_msg
                for kw in (
                    "ở đâu", "có gì", "chơi gì", "địa điểm", "tham quan", "giá vé",
                    "mấy giờ", "cảnh đẹp", "check-in", "review", "kinh nghiệm", "chùa", "cầu", "biển", "núi",
                )
            )
        ):
            return ConversationMode.DISCOVERY, "explore_places"

        # If already collecting trip slots and user gives a short answer (e.g. "đi 3 ngày", "với bạn gái")
        if collected.get("destination") and len(lower_msg.split()) <= 8:
            if collected.get("duration") or collected.get("companions") or collected.get("budget"):
                return ConversationMode.TRIP_PLANNING, "create_trip"

        # 6. Casual Conversation Mode
        return ConversationMode.CASUAL_CONVERSATION, "casual_chat"

    @classmethod
    def _classify_emotion_and_style(
        cls,
        lower_msg: str,
        mode: ConversationMode,
        collected: Dict[str, Any],
    ) -> tuple[EmotionType, SpeakingStyle, bool]:
        """Select the most authentic emotion, speaking style, and whether humor is appropriate."""
        # 1. Serious safety/emergency situations -> NEVER joke
        if any(kw in lower_msg for kw in _SERIOUS_KEYWORDS):
            return EmotionType.SERIOUS, SpeakingStyle.CLEAR_HELPFUL, False

        # 2. Tired, bad weather, sleeping late -> Empathetic & gentle, no forced jokes
        if mode == ConversationMode.TRAVEL_COMPANION or any(
            kw in lower_msg for kw in _COMPANION_EMPATHY_KEYWORDS
        ):
            return EmotionType.EMPATHETIC, SpeakingStyle.GENTLE_EMPATHETIC, False

        # 3. Cultural history, legend, origin -> Storytelling
        if any(kw in lower_msg for kw in _STORYTELLING_KEYWORDS):
            return EmotionType.STORYTELLING, SpeakingStyle.NARRATIVE, False

        # 4. Food discovery or playful banter/teasing -> Playful & witty
        if (
            mode == ConversationMode.FOOD_DISCOVERY
            or any(w in lower_msg for w in ("vui", "hài", "đùa", "ăn sập", "ngủ nướng", "team ăn uống"))
            or any(w in lower_msg for w in _PLAYFUL_TEASING_CUES)
        ):
            return EmotionType.PLAYFUL, SpeakingStyle.PLAYFUL_WITTY, True

        # 5. User expresses surprise or unexpected choice ("thật á", "wow", "đỉnh vậy", "bất ngờ")
        if any(w in lower_msg for w in ("thật á", "thật hả", "thật luôn", "wow", "đỉnh vậy", "bất ngờ", "không ngờ", "lạ vậy")):
            return EmotionType.SURPRISED, SpeakingStyle.ENTHUSIASTIC, True

        # 6. Accommodation / relaxing / slow-paced query -> Calm & reassuring
        if (
            mode == ConversationMode.ACCOMMODATION
            or "nghỉ dưỡng" in lower_msg
            or any(w in lower_msg for w in _CALM_REASSURANCE_CUES)
        ):
            return EmotionType.CALM, SpeakingStyle.WARM_FRIENDLY, True

        # 7. Starting a new trip or announcing destination ("Tôi muốn đi Đà Nẵng") -> Excited!
        if mode == ConversationMode.TRIP_PLANNING and collected.get("destination"):
            return EmotionType.EXCITED, SpeakingStyle.ENTHUSIASTIC, True

        # 8. Exploring places or asking questions -> Curious & engaging
        if mode == ConversationMode.DISCOVERY:
            return EmotionType.CURIOUS, SpeakingStyle.ENTHUSIASTIC, True

        # Default: Happy & warm
        return EmotionType.HAPPY, SpeakingStyle.WARM_FRIENDLY, True

    @classmethod
    def _determine_stage_and_next_action(
        cls,
        lower_msg: str,
        mode: ConversationMode,
        collected: Dict[str, Any],
        missing: List[str],
        chat_history: Optional[Sequence[Any]],
    ) -> tuple[ConversationStage, str, str]:
        """Decide the current stage, next_action code, and a concrete non-repetitive follow-up hint."""
        dest = collected.get("destination") or "Đà Nẵng"
        duration = collected.get("duration")
        interests = collected.get("interests") or []
        companions = collected.get("companions")
        budget = collected.get("budget")

        # Case 1: Travel Companion Mode (user is tired, hungry, raining, wants to sleep in)
        if mode == ConversationMode.TRAVEL_COMPANION:
            return (
                ConversationStage.COMPANION_SUPPORT,
                "empathize_and_adapt_plan",
                "Hỏi nhẹ nhàng xem bạn ấy muốn dời lịch sang mấy giờ hoặc đổi sang quán cafe/điểm thư giãn gần đó không.",
            )

        # Case 2: Food Discovery Mode
        if mode == ConversationMode.FOOD_DISCOVERY:
            return (
                ConversationStage.RECOMMENDING,
                "recommend_food_and_ask_taste",
                f"Gợi ý 1-2 món đặc sản chuẩn vị tại {dest} và hỏi dí dỏm xem bạn ấy thích hương vị đậm đà bản địa, hải sản tươi sống hay đồ ăn vặt chợ đêm.",
            )

        # Case 3: Accommodation Mode
        if mode == ConversationMode.ACCOMMODATION:
            return (
                ConversationStage.RECOMMENDING,
                "recommend_stay_area",
                f"Tư vấn khu vực lưu trú thuận tiện tại {dest} (như gần biển Mỹ Khê hay trung tâm sông Hàn) và hỏi xem bạn ấy thích kiểu resort nghỉ dưỡng hay khách sạn/homestay ấm cúng.",
            )

        # Case 4: Trip Planning Mode
        if mode == ConversationMode.TRIP_PLANNING:
            # Explicit generation command with destination + duration ready
            if collected.get("destination") and duration and any(
                p in lower_msg for p in ("tạo lịch trình", "lên lịch trình", "lập lịch trình", "thiết kế lịch trình")
            ):
                return (
                    ConversationStage.READY_TO_ACTION,
                    "confirm_and_generate_itinerary",
                    f"Hào hứng xác nhận đang tạo ngay lịch trình {dest} {duration} ngày cho du khách.",
                )

            # Prioritize the SINGLE most engaging missing slot without interrogating
            if "destination" in missing:
                return (
                    ConversationStage.EXPLORING_INTERESTS,
                    "ask_destination",
                    "Hỏi xem sắp tới bạn ấy đang nhắm tới vùng biển nắng ấm như Đà Nẵng, phố cổ Hội An hay thành phố nào.",
                )
            if "interests" in missing and not duration:
                return (
                    ConversationStage.EXPLORING_INTERESTS,
                    "ask_travel_style_with_humor",
                    f"Khen lựa chọn đi {dest} cực kỳ tuyệt vời, pha trò nhẹ nhàng hỏi xem bạn ấy thuộc 'team mê khám phá cảnh đẹp sống ảo' hay 'team đi du lịch chủ yếu để càn quét ẩm thực' và dự định đi mấy ngày.",
                )
            if "duration" in missing:
                return (
                    ConversationStage.COLLECT_PREFERENCES,
                    "ask_duration",
                    f"Hỏi xem chuyến đi {dest} lần này bạn ấy dự định dành ra mấy ngày để mình cân đối lịch trình vừa vặn nhất.",
                )
            if "interests" in missing:
                return (
                    ConversationStage.COLLECT_PREFERENCES,
                    "ask_interests_with_humor",
                    f"Pha trò thân thiện hỏi xem trong {duration} ngày ở {dest}, bạn ấy thích ưu tiên tắm biển, săn cảnh đẹp hay khám phá ẩm thực địa phương hơn.",
                )
            if "companions" in missing:
                return (
                    ConversationStage.COLLECT_PREFERENCES,
                    "ask_companions",
                    f"Hỏi xem chuyến đi {dest} {duration} ngày này bạn ấy đi một mình, đi cùng người thương, gia đình hay hội bạn thân để mình chọn điểm dừng chân hợp không khí nhất.",
                )
            if "budget" in missing:
                return (
                    ConversationStage.COLLECT_PREFERENCES,
                    "ask_budget_or_offer_itinerary",
                    f"Đã có điểm đến ({dest}, {duration} ngày, đi {companions}). Hỏi nhẹ xem bạn ấy có mức ngân sách dự kiến nào không, hay muốn mình lên luôn khung lịch trình {duration} ngày ngay bây giờ.",
                )

            # All core slots collected -> Ready to propose itinerary generation!
            return (
                ConversationStage.READY_TO_ACTION,
                "propose_itinerary_generation",
                f"Tóm tắt ngắn gọn ({dest} {duration} ngày, phong cách {', '.join(interests) or 'khám phá'}) và hỏi xác nhận xem bạn ấy có muốn mình tạo bản lịch trình chi tiết từng ngày lên màn hình ngay không.",
            )

        # Case 5: Discovery Mode
        if mode == ConversationMode.DISCOVERY:
            if not duration:
                return (
                    ConversationStage.EXPLORING_INTERESTS,
                    "share_story_and_bridge_to_trip",
                    f"Chia sẻ thông tin kèm một chi tiết/câu chuyện thú vị về địa điểm tại {dest}, sau đó hỏi tự nhiên xem bạn ấy có muốn ghé nơi này vào buổi sáng/tối hay cần mình ghép vào lịch trình tham quan không.",
                )
            return (
                ConversationStage.RECOMMENDING,
                "suggest_nearby_experience",
                "Gợi ý thêm một trải nghiệm hoặc món ngon ngay gần địa điểm đang nói tới để chuyến đi trọn vẹn hơn.",
            )

        # Case 6: Casual Conversation Mode
        if not chat_history:
            return (
                ConversationStage.GREETING_WARMUP,
                "proactive_warm_greeting",
                "Chào đón rạng rỡ như người bạn bản địa, pha chút hóm hỉnh và chủ động gợi mở hỏi xem hôm nay bạn ấy muốn nghe kể chuyện địa danh, tìm quán ngon hay lên lịch trình vi vu Đà Nẵng - Hội An.",
            )
        return (
            ConversationStage.EXPLORING_INTERESTS,
            "casual_banter_and_pivot_to_travel",
            "Hưởng ứng câu chuyện của người dùng một cách vui vẻ, duyên dáng rồi khéo léo dẫn dắt sang một trải nghiệm du lịch hoặc ẩm thực thú vị.",
        )

    @classmethod
    def _evaluate_user_affect_and_engagement(
        cls,
        lower_msg: str,
        chat_history: Optional[Sequence[Any]],
    ) -> tuple[str, str]:
        """Infer user's emotional state and conversational engagement level."""
        word_count = len(lower_msg.split())
        if word_count >= 10 or "!" in lower_msg or "?" in lower_msg:
            engagement = "high"
        elif word_count <= 2:
            engagement = "low"
        else:
            engagement = "medium"

        if any(kw in lower_msg for kw in _SERIOUS_KEYWORDS):
            return "urgent_concerned", engagement
        if any(w in lower_msg for w in ("buồn", "thất vọng", "cô đơn", "tủi thân", "chán", "tệ quá", "hủy chuyến", "không vui")):
            return "sad_or_frustrated", engagement
        if any(kw in lower_msg for kw in _COMPANION_EMPATHY_KEYWORDS):
            return "tired_or_inconvenienced", engagement
        if any(w in lower_msg for w in _CALM_REASSURANCE_CUES):
            return "calm_seeking", engagement
        if any(w in lower_msg for w in ("thật á", "thật hả", "không ngờ", "bất ngờ", "wow")):
            return "surprised", "high"
        if any(w in lower_msg for w in _PLAYFUL_TEASING_CUES) or any(w in lower_msg for w in ("vui", "hài", "đùa", "ăn sập")):
            return "playful", "high"
        if "?" in lower_msg or any(w in lower_msg for w in ("ở đâu", "thế nào", "tại sao", "có gì")):
            return "curious", engagement
        return "positive_engaged", engagement

    @classmethod
    def build_emotion_nlg_guidance(
        cls,
        emotion: str,
        persona_name: str,
        user_emotional_state: str = "neutral",
        chat_history: Optional[Sequence[Any]] = None,
    ) -> str:
        """Build structural, lexical, and prosodic NLG rules for the selected emotion
        so Gemini expresses emotion directly through word choice, sentence rhythm, and tone.
        """
        emo = (emotion or "happy").lower()

        # Check recent AI responses to forbid repeating the same opening phrases
        used_openers: List[str] = []
        if chat_history:
            candidate_openers = (
                "ủa", "ôi", "khoan", "thật luôn", "nghe có vẻ", "vậy chúng ta",
                "trời ơi", "á chà", "bật mí", "nói nhỏ", "yên tâm",
            )
            for msg in list(chat_history)[-4:]:
                msg_type = getattr(msg, "type", "")
                if msg_type == "ai" or msg.__class__.__name__ == "AIMessage":
                    content = str(getattr(msg, "content", "")).strip().lower()
                    for op in candidate_openers:
                        if content.startswith(op) and op not in used_openers:
                            used_openers.append(op)

        anti_repeat_note = (
            f" TUYỆT ĐỐI KHÔNG mở đầu câu bằng các cụm từ vừa dùng ở lượt trước: {', '.join(repr(x) for x in used_openers)}."
            if used_openers
            else ""
        )

        blueprints = {
            "playful": (
                "CẤU TRÚC NGÔN NGỮ PLAYFUL (HÓM HỈNH & TRÊU ĐÙA THÂN THIỆN): "
                "Dùng cấu trúc câu cảm thán pha chút giả vờ bất ngờ hoặc trêu yêu duyên dáng như bạn thân "
                "(ví dụ kiểu cấu trúc: phản xạ bất ngờ nhẹ + một câu trêu đùa thân thiện + gợi ý món ăn/trải nghiệm cực cuốn). "
                "Từ vựng giàu sức gợi, nhịp câu linh hoạt, tự nhiên."
            ),
            "excited": (
                "CẤU TRÚC NGÔN NGỮ EXCITED (HÀO HỨNG & NHIỆT HUYẾT): "
                "Mở đầu bằng câu cảm thán ngắn gọn giàu năng lượng, nhấn mạnh vẻ đẹp hoặc sự hấp dẫn thực sự của điểm đến, "
                "nhịp câu nhanh, tươi sáng, truyền cảm hứng muốn xách ba lô lên và đi ngay."
            ),
            "curious": (
                "CẤU TRÚC NGÔN NGỮ CURIOUS (TÒ MÒ & KHƠI GỢI): "
                "Thể hiện sự hứng thú thật sự với điều người dùng vừa chia sẻ, chuyển ý mượt mà và đặt 1 câu hỏi đào sâu "
                "vào gu cá nhân hoặc lý do khiến bạn ấy yêu thích điểm đến đó."
            ),
            "surprised": (
                "CẤU TRÚC NGÔN NGỮ SURPRISED (BẤT NGỜ & THÍCH THÚ): "
                "Bày tỏ sự ngạc nhiên chân thành và tán thưởng lựa chọn hoặc thông tin thú vị từ người dùng, "
                "sau đó kết nối ngay với một bí mật hoặc trải nghiệm độc đáo liên quan."
            ),
            "empathetic": (
                "CẤU TRÚC NGÔN NGỮ EMPATHETIC (ĐỒNG CẢM & ẤM ÁP): "
                "Nhịp câu chậm rãi, dịu dàng, công nhận và vỗ về cảm xúc hoặc sự mệt mỏi của người dùng trước tiên. "
                "TUYỆT ĐỐI KHÔNG pha trò, KHÔNG ép hỏi dồn dập; chỉ nhẹ nhàng trấn an rằng mình luôn ở đây đồng hành hoặc đề xuất phương án nghỉ ngơi nhẹ nhàng."
            ),
            "calm": (
                "CẤU TRÚC NGÔN NGỮ CALM (ĐIỀM TĨNH & THƯ THÁI): "
                "Cấu trúc câu ngắn, nhịp điệu khoan thai, trấn an người dùng cứ thong thả từng bước một, "
                f"{persona_name} sẽ giúp sắp xếp mọi thứ thật gọn gàng và êm ái."
            ),
            "concerned": (
                "CẤU TRÚC NGÔN NGỮ CONCERNED / SERIOUS (QUAN TÂM & KHẨN TRƯƠNG): "
                "Giọng văn rõ ràng, trấn an bình tĩnh nhưng đi thẳng vào hướng dẫn an toàn hoặc giải pháp thực tế từng bước. "
                "TUYỆT ĐỐI KHÔNG đùa cợt."
            ),
            "serious": (
                "CẤU TRÚC NGÔN NGỮ CONCERNED / SERIOUS (QUAN TÂM & KHẨN TRƯƠNG): "
                "Giọng văn rõ ràng, trấn an bình tĩnh nhưng đi thẳng vào hướng dẫn an toàn hoặc giải pháp thực tế từng bước. "
                "TUYỆT ĐỐI KHÔNG đùa cợt."
            ),
            "storytelling": (
                "CẤU TRÚC NGÔN NGỮ STORYTELLING (KỂ CHUYỆN CUỐN HÚT): "
                "Dùng ngôn từ giàu hình ảnh và âm hưởng kể chuyện bản địa để dẫn dắt người nghe vào truyền thuyết hoặc lịch sử điểm đến."
            ),
            "happy": (
                "CẤU TRÚC NGÔN NGỮ HAPPY (VUI VẺ & THÂN MẬT): "
                "Ngôn từ tươi tắn, gần gũi như đôi bạn đồng hành đang trò chuyện trên đường đi, kết nối tự nhiên với câu nói trước."
            ),
            "neutral": (
                "CẤU TRÚC NGÔN NGỮ NEUTRAL (TỰ NHIÊN & RÕ RÀNG): "
                "Giao tiếp đời thường ngắn gọn, mạch lạc, thân thiện, tránh mọi từ ngữ máy móc."
            ),
        }

        base_guide = blueprints.get(emo, blueprints["happy"])
        return f"{base_guide}{anti_repeat_note}"

    @classmethod
    def build_dynamic_directive(cls, state: DialogueState, is_voice: bool = False) -> str:
        """Build a compact, high-impact system directive injected into the RAG prompt
        so the LLM embodies the Personality Engine, Humor Strategy, and Dialogue Manager.
        """
        collected_parts = []
        c = state.collected_information
        if c.get("destination"):
            collected_parts.append(f"Điểm đến={c['destination']}")
        if c.get("duration"):
            collected_parts.append(f"Số ngày={c['duration']} ngày")
        if c.get("companions"):
            collected_parts.append(f"Đi cùng={c['companions']}")
        if c.get("interests"):
            collected_parts.append(f"Sở thích={', '.join(c['interests'])}")
        if c.get("budget"):
            collected_parts.append(f"Ngân sách={c['budget']}")
        if c.get("travel_date"):
            collected_parts.append(f"Khởi hành={c['travel_date']}")

        known_str = "; ".join(collected_parts) if collected_parts else "Chưa thu thập thông tin nào"
        missing_str = ", ".join(state.missing_information[:3]) if state.missing_information else "Đã đủ thông tin cơ bản"

        humor_rule = (
            "ĐƯỢC PHÉP pha trò nhẹ nhàng, dí dỏm, trêu đùa thân thiện kiểu bạn bè bản địa (ví dụ hỏi 'team sống ảo hay team ăn sập', 'team dậy sớm đón bình minh hay team ngủ nướng') khi phù hợp ngữ cảnh."
            if state.humor_allowed
            else "KHÔNG pha trò trong lượt này; hãy thể hiện sự thấu cảm, ấm áp hoặc kể chuyện sâu sắc."
        )

        format_rule = (
            "CHẾ ĐỘ VOICE REALTIME: Trả lời thuần văn xuôi tự nhiên 2-3 câu (45-85 từ), giàu ngữ điệu nói, đặt dấu phẩy và dấu chấm cảm/chấm hỏi tự nhiên để tạo nhịp thở cho giọng đọc TTS, KHÔNG dùng Markdown/bullet/emoji/ký hiệu đặc biệt."
            if is_voice
            else "CHẾ ĐỘ CHAT: Trả lời sinh động, tự nhiên, có thể dùng 1-2 emoji biểu cảm phù hợp nhưng tuyệt đối không rập khuôn máy móc."
        )

        nlg_line = (
            f"• Chỉ thị Ngôn ngữ Cảm xúc (Emotion-Aware NLG): {state.nlg_guidance}\n"
            if state.nlg_guidance
            else ""
        )

        return (
            f"\n=== ĐIỀU PHỐI HỘI THOẠI & CÁ TÍNH ({state.persona_name.upper()} AI - TRAVELWISE COMPANION) ===\n"
            f"• Nhân vật: Bạn là {state.persona_name} AI — hướng dẫn viên & người bạn đồng hành du lịch thông minh, hoạt bát, hóm hỉnh và giàu cảm xúc.\n"
            f"• Chế độ hiện tại: `{state.conversation_mode}` | Giai đoạn: `{state.current_stage}` | Mục tiêu: `{state.user_goal}`\n"
            f"• Tâm trạng người dùng: `{state.user_emotional_state}` (Mức độ tương tác: `{state.user_engagement_level}`)\n"
            f"• Sắc thái cảm xúc & Giọng điệu bắt buộc: `{state.emotion}` ({state.speaking_style})\n"
            f"{nlg_line}"
            f"• Thông tin ĐÃ BIẾT (TUYỆT ĐỐI KHÔNG HỎI LẠI): {known_str}\n"
            f"• Thông tin còn thiếu: {missing_str}\n"
            f"• Quy tắc hài hước & cảm xúc: {humor_rule}\n"
            f"• Hành động dẫn dắt tiếp theo (`{state.next_action}`): {state.next_question_hint}\n"
            f"• Định dạng: {format_rule}\n"
        )
