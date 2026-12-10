"""TravelWise AI Play & Quiz System Engine.

Provides an interactive, voice-first and UI-synchronized conversational quiz system
integrated with the TravelWise Proactive Emotional Companion.

Components:
- QuizCategory & QuizDifficulty
- QuizSessionState & QuizEventType
- QuizEvent
- QuizScoring
- QuizKnowledgeValidator
- QuizGenerator
- AnswerEvaluator
- QuizSession
- QuizManager
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
import logging
import random
import re
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger("travelwise.quiz")


class QuizCategory(str, Enum):
    TRAVEL_QUIZ = "TRAVEL_QUIZ"
    FOOD_QUIZ = "FOOD_QUIZ"
    GUESS_THE_PLACE = "GUESS_THE_PLACE"
    CULTURE_QUIZ = "CULTURE_QUIZ"
    FUNNY_CHALLENGE = "FUNNY_CHALLENGE"
    ADVENTURE_CHALLENGE = "ADVENTURE_CHALLENGE"

    @property
    def display_name(self) -> str:
        labels = {
            QuizCategory.TRAVEL_QUIZ: "Đố Vui Du Lịch",
            QuizCategory.FOOD_QUIZ: "Ẩm Thực Bản Địa",
            QuizCategory.GUESS_THE_PLACE: "Đoán Địa Danh Bí Ẩn",
            QuizCategory.CULTURE_QUIZ: "Văn Hóa & Lễ Hội",
            QuizCategory.FUNNY_CHALLENGE: "Thử Thách Hài Hước",
            QuizCategory.ADVENTURE_CHALLENGE: "Thử Thách Khám Phá",
        }
        return labels.get(self, "Đố Vui Du Lịch")


class QuizDifficulty(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"

    @property
    def display_name(self) -> str:
        labels = {
            QuizDifficulty.EASY: "Dễ",
            QuizDifficulty.MEDIUM: "Vừa",
            QuizDifficulty.HARD: "Khó",
        }
        return labels.get(self, "Dễ")


class QuizSessionState(str, Enum):
    IDLE = "IDLE"
    INVITING = "INVITING"
    WAITING_FOR_ACCEPTANCE = "WAITING_FOR_ACCEPTANCE"
    ASKING = "ASKING"
    WAITING_FOR_ANSWER = "WAITING_FOR_ANSWER"
    EVALUATING = "EVALUATING"
    SHOWING_RESULT = "SHOWING_RESULT"
    NEXT_QUESTION = "NEXT_QUESTION"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class QuizConversationState(str, Enum):
    """Explicit 8-state conversation state machine for hands-free voice quizzes."""

    IDLE = "IDLE"
    GENERATING_QUESTION = "GENERATING_QUESTION"
    AI_SPEAKING_QUESTION = "AI_SPEAKING_QUESTION"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    USER_SPEAKING = "USER_SPEAKING"
    PROCESSING_ANSWER = "PROCESSING_ANSWER"
    AI_RESPONDING = "AI_RESPONDING"
    QUESTION_COMPLETED = "QUESTION_COMPLETED"


class AnswerVerdict(str, Enum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    INCOMPLETE = "incomplete"
    CLARIFY = "clarify"
    EMPTY = "empty"
    ECHO_IGNORED = "echo_ignored"
    DUPLICATE_IGNORED = "duplicate_ignored"


class QuizEventType(str, Enum):
    QUIZ_INVITATION = "quiz_invitation"
    QUIZ_STARTED = "quiz_started"
    QUIZ_QUESTION = "quiz_question"
    QUIZ_HINT = "quiz_hint"
    QUIZ_ANSWER_RESULT = "quiz_answer_result"
    QUIZ_EXPLANATION = "quiz_explanation"
    QUIZ_NEXT_QUESTION = "quiz_next_question"
    QUIZ_COMPLETED = "quiz_completed"
    QUIZ_CANCELLED = "quiz_cancelled"
    QUIZ_STATE = "quiz_state"
    QUIZ_CLARIFICATION = "quiz_clarification"
    QUIZ_SILENCE_REMINDER = "quiz_silence_reminder"


def _strip_vietnamese_accents(text: str) -> str:
    s = text.lower()
    patterns = {
        "[àáảãạăắằẳẵặâấầẩẫậ]": "a",
        "[đ]": "d",
        "[èéẻẽẹêếềểễệ]": "e",
        "[ìíỉĩị]": "i",
        "[òóỏõọôốồổỗộơớờởỡợ]": "o",
        "[ùúủũụưứừửữự]": "u",
        "[ỳýỷỹỵ]": "y",
    }
    for regex, repl in patterns.items():
        s = re.sub(regex, repl, s)
    return s


def _normalize_phrase(text: str) -> str:
    cleaned = re.sub(r"[?!.,;:—–\"'()\[\]{}*~_#|`]+", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass
class QuizQuestion:
    """Represents a single verified quiz question or interactive challenge."""

    id: str
    category: QuizCategory
    difficulty: QuizDifficulty
    destination: str
    question_text: str
    options: List[str] = field(default_factory=list)  # e.g. ["A. Cầu Rồng", "B. Cầu Sông Hàn", ...]
    correct_option: Optional[str] = None  # "A", "B", "C", "D" or None for subjective challenges
    correct_answer_text: str = ""
    accepted_aliases: List[str] = field(default_factory=list)
    hint: str = ""
    explanation: str = ""
    is_subjective: bool = False

    def to_public_dict(self, question_number: int, total_questions: int) -> Dict[str, Any]:
        """Serialize question for frontend display (omits answer key while question is active)."""
        return {
            "question_id": self.id,
            "question_number": question_number,
            "total_questions": total_questions,
            "category": self.category.value,
            "category_name": self.category.display_name,
            "difficulty": self.difficulty.value,
            "difficulty_name": self.difficulty.display_name,
            "destination": self.destination,
            "question_text": self.question_text,
            "options": list(self.options),
            "hint": self.hint,
            "is_subjective": self.is_subjective,
        }


@dataclass
class ActiveQuizRecord:
    """Internal-only store keeping answer & explanation strictly separated until user answers."""

    question_id: str
    question: str
    correct_answer: str
    explanation: str
    user_answer: Optional[str] = None
    status: str = "waiting_for_user"

    def to_internal_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "correct_answer": self.correct_answer,
            "explanation": self.explanation,
            "user_answer": self.user_answer,
            "status": self.status,
        }


@dataclass
class QuizEvent:
    """Standardized Quiz Event sent over LiveKit data channel to Flutter/Web UI."""

    event: QuizEventType
    session_id: str
    turn_id: int
    emotion: str
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_payload(self) -> Dict[str, Any]:
        return {
            "type": "quiz_event",
            "event": self.event.value,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "emotion": self.emotion,
            "data": self.data,
            "timestamp": self.timestamp,
        }


@dataclass
class QuizScoring:
    """Gamification scoring engine for TravelWise Quiz."""

    BasePoints: int = 10
    StreakBonusPoints: int = 5

    total_score: int = 0
    session_score: int = 0
    current_streak: int = 0
    best_streak: int = 0
    correct_count: int = 0
    questions_answered: int = 0

    def record_answer(self, is_correct: bool) -> Tuple[int, int]:
        """Record an answer and return (points_earned, bonus_earned)."""
        self.questions_answered += 1
        if not is_correct:
            self.current_streak = 0
            return 0, 0

        self.correct_count += 1
        self.current_streak += 1
        if self.current_streak > self.best_streak:
            self.best_streak = self.current_streak

        base = self.BasePoints
        bonus = self.StreakBonusPoints if self.current_streak >= 2 else 0
        earned = base + bonus
        self.session_score += earned
        self.total_score += earned
        return base, bonus

    def reset_session_score(self) -> None:
        self.session_score = 0
        self.current_streak = 0
        self.correct_count = 0
        self.questions_answered = 0

    @property
    def traveler_level(self) -> str:
        if self.total_score >= 90:
            return "Đại Sứ Du Lịch TravelWise 🏆"
        if self.total_score >= 50:
            return "Phượt Thủ Sành Sỏi 🌟"
        if self.total_score >= 20:
            return "Thổ Địa Tập Sự 🧭"
        return "Tân Binh Xê Dịch 🎒"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_score": self.total_score,
            "session_score": self.session_score,
            "current_streak": self.current_streak,
            "best_streak": self.best_streak,
            "correct_count": self.correct_count,
            "questions_answered": self.questions_answered,
            "traveler_level": self.traveler_level,
        }


class QuizKnowledgeValidator:
    """Validates quiz questions and answer keys for factual accuracy and consistency."""

    @staticmethod
    def validate_question(q: QuizQuestion) -> bool:
        if not q.id or not q.question_text or not q.question_text.strip():
            return False

        if q.is_subjective or q.category in (
            QuizCategory.FUNNY_CHALLENGE,
            QuizCategory.ADVENTURE_CHALLENGE,
        ):
            # Subjective challenges don't require a rigid factual answer key
            return bool(q.explanation.strip() or q.hint.strip())

        # Objective factual questions must have valid answer keys and explanations
        if not q.correct_answer_text or not q.correct_answer_text.strip():
            return False
        if not q.explanation or not q.explanation.strip():
            return False
        if q.options:
            if len(q.options) < 2:
                return False
            if q.correct_option not in ("A", "B", "C", "D"):
                return False
            # Ensure correct_option letter exists in options
            matching_prefix = f"{q.correct_option}."
            if not any(opt.strip().upper().startswith(matching_prefix) for opt in q.options):
                return False

        return True


# ─── Verified TravelWise Knowledge Question Bank ─────────────────────────────

_VERIFIED_QUESTIONS: List[QuizQuestion] = [
    # 1. TRAVEL_QUIZ
    QuizQuestion(
        id="tw_dn_dragon_bridge",
        category=QuizCategory.TRAVEL_QUIZ,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Cầu Rồng ở Đà Nẵng thường phun lửa và phun nước vào lúc mấy giờ các tối cuối tuần?",
        options=[
            "A. 19 giờ tối",
            "B. 20 giờ tối",
            "C. 21 giờ tối",
            "D. 22 giờ tối",
        ],
        correct_option="C",
        correct_answer_text="21 giờ tối",
        accepted_aliases=["21h", "21 giờ", "9 giờ tối", "9h tối", "chin gio toi", "21 gio"],
        hint="Khung giờ rất đẹp sau bữa tối, đúng 9 giờ đêm nhé!",
        explanation="Cầu Rồng Đà Nẵng phun lửa và phun nước vào đúng 21h00 các tối thứ Sáu, thứ Bảy, Chủ Nhật và các ngày lễ lớn.",
    ),
    QuizQuestion(
        id="tw_dn_golden_bridge",
        category=QuizCategory.TRAVEL_QUIZ,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Cây cầu nổi tiếng nào ở Bà Nà Hills có thiết kế như dải lụa vàng được nâng đỡ bởi đôi bàn tay khổng lồ rêu phong?",
        options=[
            "A. Cầu Vàng",
            "B. Cầu Tình Yêu",
            "C. Cầu Thuận Phước",
            "D. Cầu Trần Thị Lý",
        ],
        correct_option="A",
        correct_answer_text="Cầu Vàng",
        accepted_aliases=["cau vang", "golden bridge", "cầu bàn tay", "cau ban tay"],
        hint="Tên cây cầu gắn liền với một kim loại quý màu óng ánh!",
        explanation="Cầu Vàng (Golden Bridge) tại Sun World Ba Na Hills nằm ở độ cao hơn 1.400m, là biểu tượng du lịch nổi tiếng toàn cầu của Đà Nẵng.",
    ),
    QuizQuestion(
        id="tw_dn_hai_van_pass",
        category=QuizCategory.TRAVEL_QUIZ,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Cung đèo hùng vĩ nào nằm giữa ranh giới Đà Nẵng và tỉnh Thừa Thiên Huế được mệnh danh là 'Thiên hạ đệ nhất hùng quan'?",
        options=[
            "A. Đèo Cả",
            "B. Đèo Hải Vân",
            "C. Đèo Ngang",
            "D. Đèo Pha Đin",
        ],
        correct_option="B",
        correct_answer_text="Đèo Hải Vân",
        accepted_aliases=["deo hai van", "hải vân", "hai van", "hải vân quan"],
        hint="Tên đèo có chữ 'Hải' (biển) và 'Vân' (mây) vì quanh năm mây phủ trên biển!",
        explanation="Đèo Hải Vân dài khoảng 21km vắt qua dãy Bạch Mã, nơi vua Lê Thánh Tông từng phong tặng danh hiệu 'Thiên hạ đệ nhất hùng quan'.",
    ),
    QuizQuestion(
        id="tw_dn_han_river_bridge",
        category=QuizCategory.TRAVEL_QUIZ,
        difficulty=QuizDifficulty.HARD,
        destination="Đà Nẵng",
        question_text="Cây cầu nào ở Đà Nẵng là cây cầu quay duy nhất tại Việt Nam có thể xoay 90 độ dọc theo dòng sông để tàu lớn qua lại vào ban đêm?",
        options=[
            "A. Cầu Nguyễn Văn Trỗi",
            "B. Cầu Thuận Phước",
            "C. Cầu Sông Hàn",
            "D. Cầu Tiên Sơn",
        ],
        correct_option="C",
        correct_answer_text="Cầu Sông Hàn",
        accepted_aliases=["cau song han", "cầu sông hàn", "sông hàn"],
        hint="Cây cầu mang tên chính dòng sông biểu tượng chảy giữa lòng thành phố Đà Nẵng!",
        explanation="Cầu Sông Hàn khánh thành năm 2000 là cây cầu dây văng quay đầu tiên do kỹ sư và người dân Đà Nẵng đóng góp xây dựng, thường quay vào cuối tuần.",
    ),
    # 2. FOOD_QUIZ
    QuizQuestion(
        id="tw_food_mi_quang",
        category=QuizCategory.FOOD_QUIZ,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Khi ăn một tô Mì Quảng chuẩn vị Đà Nẵng, thứ đồ ăn kèm giòn rụm nào sau đây hầu như không thể thiếu?",
        options=[
            "A. Quẩy nóng",
            "B. Bánh tráng nướng mè (bánh đa)",
            "C. Bánh phồng tôm",
            "D. Bánh mì bơ tỏi",
        ],
        correct_option="B",
        correct_answer_text="Bánh tráng nướng mè",
        accepted_aliases=["banh trang", "bánh tráng", "bánh tráng nướng", "bánh đa", "banh da"],
        hint="Một loại bánh nướng giòn có rắc thật nhiều hạt mè đen thơm phức!",
        explanation="Mì Quảng chuẩn vị Đà Nẵng luôn có ít nước nhân đậm đà, rau sống tươi, đậu phộng rang và đặc biệt là bánh tráng mè nướng bẻ nhỏ giòn rụm.",
    ),
    QuizQuestion(
        id="tw_food_bun_cha_ca_dn",
        category=QuizCategory.FOOD_QUIZ,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Món Bún chả cá trứ danh của Đà Nẵng có vị ngọt thanh tự nhiên trong nước dùng chủ yếu được ninh từ xương cá cùng các loại rau củ nào?",
        options=[
            "A. Khoai tây và cà rốt",
            "B. Bí đỏ, bắp cải, su hào và măng tươi",
            "C. Nấm hương và củ sen",
            "D. Đậu bắp và bạc hà",
        ],
        correct_option="B",
        correct_answer_text="Bí đỏ, bắp cải, su hào và măng",
        accepted_aliases=["bi do", "bí đỏ", "bắp cải", "su hào", "măng", "bí đỏ bắp cải"],
        hint="Nước lèo có vị ngọt béo của miếng bí màu cam, bắp cải và măng giòn sần sật, ăn kèm chút mắm ruốc!",
        explanation="Bún chả cá Đà Nẵng nổi tiếng với chả cá thu/cá mối dai ngon, nước dùng ninh từ xương cá cùng bí đỏ, bắp cải, su hào, cà chua và dứa.",
    ),
    QuizQuestion(
        id="tw_food_goi_ca_nam_o",
        category=QuizCategory.FOOD_QUIZ,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Làng chài cổ Nam Ô ở quận Liên Chiểu, Đà Nẵng nổi tiếng khắp cả nước với món gỏi đặc sản làm từ loài cá tươi nào?",
        options=[
            "A. Cá trích",
            "B. Cá lóc",
            "C. Cá chép",
            "D. Cá rô đồng",
        ],
        correct_option="A",
        correct_answer_text="Cá trích",
        accepted_aliases=["ca trich", "cá trích", "gỏi cá trích", "goi ca trich"],
        hint="Loài cá biển nhỏ đánh bắt gần bờ, thịt ngọt thơm, trộn thính gạo rang ăn kèm rau rừng!",
        explanation="Gỏi cá Nam Ô Đà Nẵng được chế biến từ cá trích tươi rói, có hai loại gỏi khô và gỏi ướt, cuốn bánh tráng với hàng chục loại lá rừng Sơn Trà, Hải Vân.",
    ),
    QuizQuestion(
        id="tw_food_banh_trang_thit_heo",
        category=QuizCategory.FOOD_QUIZ,
        difficulty=QuizDifficulty.HARD,
        destination="Đà Nẵng",
        question_text="Đặc sản 'Bánh tráng cuốn thịt heo hai đầu da' Đà Nẵng ngon trọn vị nhất là nhờ chấm cùng loại nước chấm đặc trưng nào?",
        options=[
            "A. Nước mắm chua ngọt",
            "B. Mắm nêm pha dứa (thơm) ớt tỏi",
            "C. Tương đậu phộng",
            "D. Muối tiêu chanh",
        ],
        correct_option="B",
        correct_answer_text="Mắm nêm",
        accepted_aliases=["mam nem", "mắm nêm", "mắm nêm pha dứa", "mắm nêm đà nẵng"],
        hint="Một loại mắm lên men đậm đà của miền Trung, pha thêm dứa băm, tỏi ớt thơm nồng!",
        explanation="Linh hồn của món bánh tráng cuốn thịt heo hai đầu da chính là chén mắm nêm miền Trung pha cùng dứa (thơm) băm nhuyễn, ớt, tỏi và sả.",
    ),
    # 3. GUESS_THE_PLACE
    QuizQuestion(
        id="tw_guess_my_khe_beach",
        category=QuizCategory.GUESS_THE_PLACE,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Đố bạn biết đây là bãi biển nào ở Đà Nẵng: Bờ cát trắng mịn trải dài, sóng êm, nước ấm quanh năm và từng được tạp chí Forbes bình chọn là một trong 6 bãi biển quyến rũ nhất hành tinh?",
        options=[
            "A. Biển Mỹ Khê",
            "B. Biển Nam Ô",
            "C. Biển Xuân Thiều",
            "D. Bãi Đa",
        ],
        correct_option="A",
        correct_answer_text="Biển Mỹ Khê",
        accepted_aliases=["my khe", "mỹ khê", "bien my khe", "bãi biển mỹ khê"],
        hint="Bãi biển nằm ngay trục đường Võ Nguyên Giáp sầm uất nhất Đà Nẵng!",
        explanation="Bãi biển Mỹ Khê Đà Nẵng nổi tiếng thế giới với bờ cát trắng mịn, độ dốc thoai thoải an toàn và khung cảnh bình minh tuyệt đẹp nhìn về bán đảo Sơn Trà.",
    ),
    QuizQuestion(
        id="tw_guess_son_tra",
        category=QuizCategory.GUESS_THE_PLACE,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Đoán địa danh nhé: Nơi được mệnh danh là 'Lá phổi xanh' của Đà Nẵng, có chùa Linh Ứng với tượng Phật Bà cao 67m hướng ra biển và loài Voọc chà vá chân nâu quý hiếm?",
        options=[
            "A. Ngũ Hành Sơn",
            "B. Bán đảo Sơn Trà",
            "C. Đèo Hải Vân",
            "D. Hòa Phú Thành",
        ],
        correct_option="B",
        correct_answer_text="Bán đảo Sơn Trà",
        accepted_aliases=["son tra", "sơn trà", "ban dao son tra", "núi sơn trà"],
        hint="Một bán đảo vươn mình ra biển Đông, nơi có chùa Linh Ứng Bãi Bụt và Đỉnh Bàn Cờ!",
        explanation="Bán đảo Sơn Trà là khu bảo tồn thiên nhiên tuyệt đẹp của Đà Nẵng, nơi sinh sống của 'Nữ hoàng linh trưởng' Voọc chà vá chân nâu.",
    ),
    QuizQuestion(
        id="tw_guess_ngu_hanh_son",
        category=QuizCategory.GUESS_THE_PLACE,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Đây là thắng cảnh nào tại Đà Nẵng: Quần thể 5 ngọn núi đá vôi nhô lên ven biển, đặt tên theo 5 yếu tố Kim, Mộc, Thủy, Hỏa, Thổ cùng làng nghề điêu khắc đá Non Nước?",
        options=[
            "A. Bãi Rạng",
            "B. Núi Thần Tài",
            "C. Danh thắng Ngũ Hành Sơn",
            "D. Giếng Trời",
        ],
        correct_option="C",
        correct_answer_text="Ngũ Hành Sơn",
        accepted_aliases=["ngu hanh son", "ngũ hành sơn", "núi ngũ hành sơn", "non nước"],
        hint="Tên danh thắng gắn liền với học thuyết 5 nguyên tố tự nhiên trong văn hóa phương Đông!",
        explanation="Danh thắng Ngũ Hành Sơn Đà Nẵng gồm 5 ngọn núi Kim Sơn, Mộc Sơn, Thủy Sơn, Hỏa Sơn và Thổ Sơn với nhiều hang động huyền ảo như động Huyền Không.",
    ),
    # 4. CULTURE_QUIZ
    QuizQuestion(
        id="tw_culture_diff_fireworks",
        category=QuizCategory.CULTURE_QUIZ,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Lễ hội Pháo hoa Quốc tế Đà Nẵng (DIFF) thường được tổ chức trình diễn bên bờ dòng sông thơ mộng nào chạy giữa lòng thành phố?",
        options=[
            "A. Sông Cu Đê",
            "B. Sông Hàn",
            "C. Sông Cổ Cò",
            "D. Sông Cẩm Lệ",
        ],
        correct_option="B",
        correct_answer_text="Sông Hàn",
        accepted_aliases=["song han", "sông hàn"],
        hint="Dòng sông gắn với cây cầu quay đầu tiên của Việt Nam mang tên chính dòng sông này!",
        explanation="Lễ hội Pháo hoa Quốc tế Đà Nẵng (DIFF) tỏa sáng trên bầu trời sông Hàn, đưa Đà Nẵng trở thành 'Thành phố lễ hội và sự kiện hàng đầu châu Á'.",
    ),
    QuizQuestion(
        id="tw_culture_quan_the_am_dn",
        category=QuizCategory.CULTURE_QUIZ,
        difficulty=QuizDifficulty.HARD,
        destination="Đà Nẵng",
        question_text="Lễ hội truyền thống lớn nào được tổ chức vào ngày 19 tháng 2 Âm lịch hằng năm tại khu danh thắng Ngũ Hành Sơn, Đà Nẵng và đã được công nhận là Di sản văn hóa phi vật thể quốc gia?",
        options=[
            "A. Lễ hội Cầu Ngư",
            "B. Lễ hội Quán Thế Âm Ngũ Hành Sơn",
            "C. Lễ hội Đình làng Hải Châu",
            "D. Lễ hội Đua thuyền sông Hàn",
        ],
        correct_option="B",
        correct_answer_text="Lễ hội Quán Thế Âm",
        accepted_aliases=["quan the am", "quán thế âm", "lễ hội quán thế âm", "le hoi quan the am"],
        hint="Lễ hội văn hóa tâm linh Phật giáo nổi tiếng diễn ra dưới chân núi Kim Sơn thuộc Ngũ Hành Sơn!",
        explanation="Lễ hội Quán Thế Âm Ngũ Hành Sơn Đà Nẵng diễn ra vào ngày 19/2 Âm lịch hằng năm, thu hút hàng vạn du khách và Phật tử về cầu bình an.",
    ),
    # 5. FUNNY_CHALLENGE
    QuizQuestion(
        id="tw_funny_food_choice",
        category=QuizCategory.FUNNY_CHALLENGE,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Thử thách vui nè: Nếu tối nay được bao ăn sập chợ đêm Sơn Trà nhưng chỉ được chọn 1 món duy nhất, bạn sẽ chọn Tôm hùm nướng phô mai hay 10 ly chè sầu Liên? Nói lý do hài hước nhất nha!",
        options=[
            "A. Tôm hùm nướng phô mai cho sang chảnh!",
            "B. 10 ly chè sầu Liên cho ngọt ngào!",
            "C. Rủ bạn đồng hành đi ăn cả hai rồi chia đôi!",
        ],
        correct_option="C",
        correct_answer_text="Ăn cả hai cho đã cơn thèm",
        accepted_aliases=["a", "b", "c", "tôm hùm", "chè sầu", "cả hai"],
        hint="Câu hỏi thử độ tâm hồn ăn uống, bạn chọn phương án nào hay tự sáng tạo câu trả lời đều ăn điểm hết nha!",
        explanation="Đi du lịch là phải chiều chuộng chiếc bụng đói! Dù chọn tôm hùm hay chè sầu thì tâm hồn ăn uống của bạn cũng đạt điểm 10 tuyệt đối!",
        is_subjective=True,
    ),
    QuizQuestion(
        id="tw_funny_ dialect",
        category=QuizCategory.FUNNY_CHALLENGE,
        difficulty=QuizDifficulty.MEDIUM,
        destination="Đà Nẵng",
        question_text="Thử thách tiếng địa phương xứ Quảng - Đà Nẵng: Khi người Đà Nẵng hỏi bạn 'Đi mô rứa, răng chưa ăn chi?', bạn hiểu câu này nghĩa là gì nè?",
        options=[
            "A. Đi đâu đấy, sao chưa ăn gì?",
            "B. Đi mua dừa, răng đau không ăn được?",
            "C. Đi chơi xa, bao giờ mới về?",
        ],
        correct_option="A",
        correct_answer_text="Đi đâu đấy, sao chưa ăn gì?",
        accepted_aliases=["đi đâu", "sao chưa ăn gì", "di dau day", "sao chua an gi"],
        hint="'Mô' là đâu, 'rứa' là thế/đấy, 'răng' là sao, còn 'chi' là gì đó bạn ơi!",
        explanation="Trong phương ngữ Quảng - Đà thân thương: 'Mô' = đâu, 'Rứa' = thế, 'Răng' = tại sao, 'Chi' = gì. Nghe vừa mộc mạc vừa dễ thương đúng không nè!",
    ),
    # 6. ADVENTURE_CHALLENGE
    QuizQuestion(
        id="tw_adventure_sunrise",
        category=QuizCategory.ADVENTURE_CHALLENGE,
        difficulty=QuizDifficulty.EASY,
        destination="Đà Nẵng",
        question_text="Thử thách khám phá: Nếu sáng mai thức dậy lúc 5h sáng ở Đà Nẵng, bạn muốn cùng mình chạy xe lên đỉnh Bàn Cờ săn mây hay ra biển Mỹ Khê đón bình minh và kéo lưới cùng ngư dân?",
        options=[
            "A. Lên Đỉnh Bàn Cờ săn mây ngắm toàn cảnh!",
            "B. Ra biển Mỹ Khê đón bình minh mát rượi!",
            "C. Đi biển trước rồi phóng lên núi uống cà phê luôn!",
        ],
        correct_option="C",
        correct_answer_text="Trải nghiệm bình minh Đà Nẵng",
        accepted_aliases=["a", "b", "c", "bàn cờ", "mỹ khê", "bình minh", "săn mây"],
        hint="Không có đáp án sai đâu nha, chọn hành trình nào hợp gu phiêu lưu của bạn nhất nhé!",
        explanation="Cả hai đều là trải nghiệm tuyệt đỉnh ở Đà Nẵng! Bình minh biển Mỹ Khê từng được Forbes vinh danh là một trong những bãi biển quyến rũ nhất hành tinh.",
        is_subjective=True,
    ),
]


class QuizGenerator:
    """Generates contextual, non-repetitive quiz questions from verified knowledge."""

    def __init__(self) -> None:
        self._used_question_ids: set[str] = set()
        self._validated_bank: List[QuizQuestion] = [
            q for q in _VERIFIED_QUESTIONS if QuizKnowledgeValidator.validate_question(q)
        ]

    def reset_history(self) -> None:
        self._used_question_ids.clear()

    def generate_questions(
        self,
        count: int = 3,
        category: Optional[QuizCategory] = None,
        difficulty: Optional[QuizDifficulty] = None,
        destination: Optional[str] = None,
    ) -> List[QuizQuestion]:
        """Select up to `count` verified questions prioritized by destination, category, and difficulty."""
        candidates = [q for q in self._validated_bank if q.id not in self._used_question_ids]
        if len(candidates) < count:
            # Recycle pool if user plays multiple rounds
            self._used_question_ids.clear()
            candidates = list(self._validated_bank)

        def score_candidate(q: QuizQuestion) -> int:
            s = 0
            if category and q.category == category:
                s += 10
            if destination and destination.lower() in q.destination.lower():
                s += 6
            if difficulty and q.difficulty == difficulty:
                s += 4
            return s

        # Shuffle first for variety among equal-scoring items, then sort by relevance score
        shuffled = list(candidates)
        random.shuffle(shuffled)
        shuffled.sort(key=score_candidate, reverse=True)

        selected = shuffled[: max(1, count)]
        for q in selected:
            self._used_question_ids.add(q.id)
        return selected


# ─── Intent & Answer Evaluation ──────────────────────────────────────────────

_QUIZ_START_PATTERNS = (
    "chơi đố vui", "đố vui", "chơi quiz", "trò chơi", "chơi trò chơi", "đố mình",
    "đố tôi", "đố bạn", "chơi đoán", "đoán địa danh", "thử thách vui", "chơi game",
    "bắt đầu quiz", "vào quiz", "chơi tiếp", "ván mới", "chơi ván nữa", "play quiz",
    "start quiz", "quiz đi",
)

_QUIZ_ACCEPT_PATTERNS = (
    "chơi luôn", "ok chơi", "oke chơi", "đồng ý", "chơi đi", "được đấy", "được luôn",
    "có chứ", "có nha", "có nhé", "thử xem", "bắt đầu đi", "triển luôn", "triển đi",
    "ok", "oke", "okie", "yes", "let's go", "chốt", "chơi", "dạ có", "ừ chơi",
)

_QUIZ_REJECT_PATTERNS = (
    "không chơi", "thôi không", "để sau", "lúc khác", "bận rồi", "không thích",
    "thôi nha", "thôi nhé", "không đâu", "chưa muốn", "no thanks", "skip quiz",
)

_QUIZ_HINT_PATTERNS = (
    "gợi ý", "cho xin gợi ý", "xin gợi ý", "mách nước", "khó quá", "cíu", "cứu mình",
    "hint", "clue", "bật mí",
)

_QUIZ_SKIP_PATTERNS = (
    "bỏ qua", "câu tiếp", "câu khác", "đổi câu", "qua câu", "không biết câu này",
    "chịu thôi", "bó tay", "skip", "next question", "next đi",
)

_QUIZ_END_PATTERNS = (
    "dừng chơi", "nghỉ chơi", "thoát trò chơi", "thoát quiz", "kết thúc quiz",
    "dừng quiz", "không chơi nữa", "thôi nghỉ", "stop quiz", "exit quiz", "end quiz",
    "quit quiz",
)

_QUIZ_RESUME_PATTERNS = (
    "tiếp tục đố vui", "chơi tiếp quiz", "tiếp tục quiz", "chơi lại ván vừa rồi",
    "tiếp tục trò chơi", "resume quiz", "continue quiz",
)

_INCOMPLETE_FILLERS = {
    "ừm", "um", "ờ", "à", "ờm", "hả", "ơ", "thì", "là", "cái", "con", "chắc",
    "hình", "như", "để", "xem", "khoan", "đợi", "chút", "từ", "gì", "đó", "nào",
}


class AnswerEvaluator:
    """Evaluates voice or text answers with semantic equivalence and Vietnamese normalization."""

    @staticmethod
    def is_probable_echo(candidate_text: str, ai_spoken_text: str) -> bool:
        """Detect when STT accidentally transcribed the AI's own spoken question/options."""
        cand_no_acc = _strip_vietnamese_accents(_normalize_phrase(candidate_text))
        ai_no_acc = _strip_vietnamese_accents(_normalize_phrase(ai_spoken_text))
        if not cand_no_acc or not ai_no_acc:
            return False

        # Never treat explicit user selection or quiz control phrases as AI echo
        if re.match(
            r"^(?:(?:minh|toi|em|anh|chi|cho\s+minh|cho\s+toi)\s+)?(?:chon|chot|dap\s+an|cau|phuong\s+an|goi\s+y|bo\s+qua|dung|thoat)\b",
            cand_no_acc,
        ):
            return False

        # Never treat concise option letters/numbers/times like "a", "c", "c 21 gio toi", "21 gio" as AI echo
        if len(cand_no_acc.split()) <= 4 and re.match(r"^(?:[abcd](?:\s+\d.*)?|\d+\s*(?:gio|h)(?:\s+\w+)?)$", cand_no_acc):
            return False

        if len(cand_no_acc) >= 24 and cand_no_acc in ai_no_acc:
            return True

        cand_tokens = [t for t in cand_no_acc.split() if len(t) >= 2]
        ai_tokens = set(t for t in ai_no_acc.split() if len(t) >= 2)
        if len(cand_tokens) >= 5 and ai_tokens:
            overlap = sum(1 for t in cand_tokens if t in ai_tokens) / len(cand_tokens)
            if overlap >= 0.75:
                return True
        return False

    @staticmethod
    def is_incomplete_or_ambiguous(text: str) -> bool:
        """Detect hesitant/incomplete voice fragments that should prompt clarification."""
        raw = (text or "").strip()
        if not raw:
            return False
        norm = _normalize_phrase(raw)
        no_acc = _strip_vietnamese_accents(norm)
        tokens = norm.split()

        # Trailing ellipsis or clear incomplete hesitation prefixes
        if raw.endswith("...") or raw.endswith("…"):
            return True

        hesitation_prefixes = (
            "hinh nhu", "hình như", "de xem", "để xem", "chac la", "chắc là",
            "cai gi", "cái gì", "cau gi", "cầu gì", "mon gi", "món gì",
            "cho minh nghi", "cho mình nghĩ",
        )
        if any(no_acc == _strip_vietnamese_accents(p) or no_acc.startswith(_strip_vietnamese_accents(p) + " ") for p in hesitation_prefixes):
            # If user also explicitly added a letter ("chắc là đáp án C") or a multi-word noun phrase, don't block
            if not re.search(r"\b(?:đáp\s*án|dap\s*an|chọn|chon|câu|cau|ý|y)?\s*[abcd]\b", norm) and len(tokens) <= 5:
                return True

        # Pure filler noises ("ừm à", "ờ", "khoan đã...")
        if tokens and all(t in _INCOMPLETE_FILLERS for t in tokens):
            return True

        return False

    @staticmethod
    def detect_quiz_command(text: str, current_state: QuizSessionState) -> Optional[str]:
        """Classify user utterance into a quiz control command if applicable.

        Returns one of:
        'start_quiz', 'resume_quiz', 'accept_quiz', 'reject_quiz',
        'request_hint', 'skip_question', 'end_quiz', or None.
        """
        norm = _normalize_phrase(text)
        if not norm:
            return None

        no_acc = _strip_vietnamese_accents(norm)

        # 1. Explicit end/exit command during an active session
        if current_state not in (QuizSessionState.IDLE, QuizSessionState.COMPLETED, QuizSessionState.CANCELLED):
            if any(p in norm for p in _QUIZ_END_PATTERNS) or any(
                _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_END_PATTERNS
            ):
                return "end_quiz"

        # 2. Resume paused quiz if user asks to continue
        if current_state in (QuizSessionState.IDLE, QuizSessionState.CANCELLED):
            if any(p in norm for p in _QUIZ_RESUME_PATTERNS) or any(
                _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_RESUME_PATTERNS
            ):
                return "resume_quiz"

        # 3. Waiting for invitation acceptance
        if current_state in (QuizSessionState.INVITING, QuizSessionState.WAITING_FOR_ACCEPTANCE):
            if any(p in norm for p in _QUIZ_REJECT_PATTERNS) or norm in ("không", "thôi", "no", "khong"):
                return "reject_quiz"
            if any(p in norm for p in _QUIZ_ACCEPT_PATTERNS) or any(
                _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_ACCEPT_PATTERNS
            ):
                return "accept_quiz"

        # 4. During an active question
        if current_state in (QuizSessionState.ASKING, QuizSessionState.WAITING_FOR_ANSWER):
            if any(p in norm for p in _QUIZ_HINT_PATTERNS) or any(
                _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_HINT_PATTERNS
            ):
                return "request_hint"
            if any(p in norm for p in _QUIZ_SKIP_PATTERNS) or any(
                _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_SKIP_PATTERNS
            ):
                return "skip_question"

        # 5. Explicit request to start a quiz at any time
        if any(p in norm for p in _QUIZ_START_PATTERNS) or any(
            _strip_vietnamese_accents(p) in no_acc for p in _QUIZ_START_PATTERNS
        ):
            return "start_quiz"

        return None

    @staticmethod
    def infer_requested_category(text: str) -> Optional[QuizCategory]:
        norm = _normalize_phrase(text)
        if any(w in norm for w in ["ẩm thực", "món ăn", "đồ ăn", "ăn uống", "food"]):
            return QuizCategory.FOOD_QUIZ
        if any(w in norm for w in ["đoán địa danh", "đoán nơi", "đoán chỗ", "guess"]):
            return QuizCategory.GUESS_THE_PLACE
        if any(w in norm for w in ["văn hóa", "lễ hội", "lịch sử", "culture"]):
            return QuizCategory.CULTURE_QUIZ
        if any(w in norm for w in ["hài hước", "vui nhộn", "funny", "cười"]):
            return QuizCategory.FUNNY_CHALLENGE
        if any(w in norm for w in ["khám phá", "phiêu lưu", "mạo hiểm", "adventure"]):
            return QuizCategory.ADVENTURE_CHALLENGE
        return None

    @staticmethod
    def infer_requested_difficulty(text: str) -> Optional[QuizDifficulty]:
        norm = _normalize_phrase(text)
        if any(w in norm for w in ["khó", "hard", "siêu khó"]):
            return QuizDifficulty.HARD
        if any(w in norm for w in ["vừa", "trung bình", "medium"]):
            return QuizDifficulty.MEDIUM
        if any(w in norm for w in ["dễ", "easy"]):
            return QuizDifficulty.EASY
        return None

    @staticmethod
    def classify_answer_local(
        question: QuizQuestion,
        user_answer: str,
        stt_confidence: Optional[float] = None,
    ) -> Tuple[AnswerVerdict, str, bool]:
        """Classify user's answer locally and indicate whether LLM semantic check is helpful.

        Returns:
            (verdict, matched_choice_or_text, needs_llm_semantic_check)
        """
        raw = (user_answer or "").strip()
        if not raw:
            return AnswerVerdict.EMPTY, "", False

        if stt_confidence is not None and stt_confidence < 0.55:
            return AnswerVerdict.CLARIFY, raw, False

        if AnswerEvaluator.is_incomplete_or_ambiguous(raw):
            return AnswerVerdict.INCOMPLETE, raw, False

        norm = _normalize_phrase(raw)
        no_acc = _strip_vietnamese_accents(norm)

        # 1. Subjective / Funny / Adventure challenge: any substantive response wins
        if question.is_subjective or question.category in (
            QuizCategory.FUNNY_CHALLENGE,
            QuizCategory.ADVENTURE_CHALLENGE,
        ):
            return AnswerVerdict.CORRECT, raw, False

        # 2. Check explicit multiple-choice letter ("A", "Đáp án B", "Câu C", "Chọn C 21 giờ tối", "Mình chọn C")
        letter_match = re.match(
            r"^(?:(?:mình|minh|tôi|toi|em|anh|chị|chi|cho\s*mình|cho\s*minh|cho\s*tôi|cho\s*toi)\s+)?"
            r"(?:(?:chọn|chon|chốt|chot)\s+)?"
            r"(?:(?:đáp\s*án|dap\s*an|câu|cau|phương\s*án|phuong\s*an|ý|y)\s+)?"
            r"([abcd])(?:\b|[.\s:]|$)",
            norm,
            flags=re.IGNORECASE,
        )
        if letter_match:
            chosen_letter = letter_match.group(1).upper()
            if question.correct_option and chosen_letter == question.correct_option.upper():
                return AnswerVerdict.CORRECT, chosen_letter, False
            if len(norm.split()) <= 4 and question.correct_option:
                return AnswerVerdict.INCORRECT, chosen_letter, False

        # 3. Check normalized correct_answer_text and accepted_aliases
        target_norm = _normalize_phrase(question.correct_answer_text)
        target_no_acc = _strip_vietnamese_accents(target_norm)

        if target_norm and (target_norm in norm or (norm in target_norm and len(norm) >= 4)):
            return AnswerVerdict.CORRECT, question.correct_answer_text, False
        if target_no_acc and (target_no_acc in no_acc or (no_acc in target_no_acc and len(no_acc) >= 4)):
            return AnswerVerdict.CORRECT, question.correct_answer_text, False

        for alias in question.accepted_aliases:
            alias_norm = _normalize_phrase(alias)
            alias_no_acc = _strip_vietnamese_accents(alias_norm)
            if not alias_norm:
                continue
            if alias_norm in norm or alias_no_acc in no_acc:
                return AnswerVerdict.CORRECT, question.correct_answer_text, False

        # 4. Match against wrong or right option body text explicitly
        if question.options:
            for opt in question.options:
                opt_clean = opt.strip()
                opt_letter = opt_clean[:1].upper() if opt_clean else ""
                opt_body = re.sub(r"^[A-Da-d]\.\s*", "", opt_clean)
                opt_norm = _normalize_phrase(opt_body)
                opt_no_acc = _strip_vietnamese_accents(opt_norm)
                if not opt_norm:
                    continue
                if opt_norm in norm or opt_no_acc in no_acc:
                    if question.correct_option and opt_letter == question.correct_option.upper():
                        return AnswerVerdict.CORRECT, opt_body, False
                    if question.correct_option:
                        return AnswerVerdict.INCORRECT, opt_body, False

        # 5. Token overlap for Vietnamese paraphrases / different wordings (e.g. "cây cầu vàng bàn tay")
        if target_no_acc:
            target_tokens = {t for t in target_no_acc.split() if len(t) >= 2}
            cand_tokens = {t for t in no_acc.split() if len(t) >= 2}
            if target_tokens and cand_tokens:
                recall = len(target_tokens & cand_tokens) / len(target_tokens)
                if recall >= 0.75:
                    return AnswerVerdict.CORRECT, question.correct_answer_text, False

        # Unmatched multi-word Vietnamese phrase: ask Gemini semantic evaluator if available
        return AnswerVerdict.INCORRECT, raw, True

    @staticmethod
    def evaluate_answer(question: QuizQuestion, user_answer: str) -> Tuple[bool, str]:
        """Evaluate user's spoken or typed answer against a QuizQuestion.

        Returns:
            (is_correct: bool, matched_choice_or_normalized: str)
        """
        verdict, matched, _ = AnswerEvaluator.classify_answer_local(question, user_answer)
        return (verdict == AnswerVerdict.CORRECT), matched


@dataclass
class QuizSession:
    """Tracks state and progress of an active quiz game."""

    session_id: str = field(default_factory=lambda: f"quiz_{uuid.uuid4().hex[:8]}")
    state: QuizSessionState = QuizSessionState.IDLE
    conversation_state: QuizConversationState = QuizConversationState.IDLE
    category: QuizCategory = QuizCategory.TRAVEL_QUIZ
    difficulty: QuizDifficulty = QuizDifficulty.EASY
    destination: Optional[str] = None
    questions: List[QuizQuestion] = field(default_factory=list)
    current_index: int = 0
    hint_used_for_current: bool = False
    started_at: float = field(default_factory=time.time)
    active_record: Optional[ActiveQuizRecord] = None
    answered_question_ids: set[str] = field(default_factory=set)
    question_waiting_since_ts: float = 0.0
    silence_stage: int = 0  # 0 = none, 1 = gentle reminder sent, 2 = hint offered
    last_spoken_question_text: str = ""

    @property
    def current_question(self) -> Optional[QuizQuestion]:
        if 0 <= self.current_index < len(self.questions):
            return self.questions[self.current_index]
        return None

    @property
    def total_questions(self) -> int:
        return len(self.questions)

    @property
    def is_active(self) -> bool:
        return self.state in (
            QuizSessionState.INVITING,
            QuizSessionState.WAITING_FOR_ACCEPTANCE,
            QuizSessionState.ASKING,
            QuizSessionState.WAITING_FOR_ANSWER,
            QuizSessionState.EVALUATING,
            QuizSessionState.SHOWING_RESULT,
            QuizSessionState.NEXT_QUESTION,
        )


@dataclass
class QuizTurnOutput:
    """Result of handling a quiz interaction turn: spoken reply, emotion, and events to emit."""

    handled: bool
    spoken_text: str = ""
    emotion: str = "playful"
    events: List[QuizEvent] = field(default_factory=list)
    is_question_turn: bool = False
    is_feedback_turn: bool = False
    has_next_question: bool = False
    requires_clarification: bool = False
    is_silence_nudge: bool = False


class QuizManager:
    """Coordinates Quiz sessions, proactive invitations, scoring, emotions, and events."""

    def __init__(
        self,
        persona_name: str = "Linh",
        invitation_cooldown_seconds: float = 60.0,
        max_unsolicited_invitations: int = 2,
        default_quiz_length: int = 3,
    ) -> None:
        self.persona_name = persona_name
        self.invitation_cooldown = invitation_cooldown_seconds
        self.max_unsolicited_invitations = max_unsolicited_invitations
        self.default_quiz_length = default_quiz_length

        self.generator = QuizGenerator()
        self.scoring = QuizScoring()
        self.session: QuizSession = QuizSession()

        self.last_invitation_ts: float = 0.0
        self.unsolicited_invitations_count: int = 0
        self.user_rejected_invitation: bool = False
        self.paused_session: Optional[QuizSession] = None
        self.paused_scoring_snapshot: Optional[Dict[str, Any]] = None

    @property
    def is_quiz_active(self) -> bool:
        return self.session.is_active

    @property
    def conversation_state(self) -> QuizConversationState:
        return self.session.conversation_state

    @property
    def can_resume(self) -> bool:
        return self.paused_session is not None and self.paused_session.current_question is not None

    def transition_conversation_state(
        self,
        new_state: QuizConversationState,
        reason: str = "",
        turn_id: int = 1,
        emotion: str = "curious",
    ) -> QuizEvent:
        """Explicitly transition the 8-state voice quiz conversation machine with structured logging."""
        prev = self.session.conversation_state
        self.session.conversation_state = new_state
        if prev != new_state:
            logger.info(
                "🔄 [QuizState] %s -> %s (session=%s, reason=%s)",
                prev.value,
                new_state.value,
                self.session.session_id,
                reason or "transition",
            )
        q = self.session.current_question
        return QuizEvent(
            event=QuizEventType.QUIZ_STATE,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion=emotion,
            data={
                "conversation_state": new_state.value,
                "previous_state": prev.value,
                "session_state": self.session.state.value,
                "question_id": q.id if q else None,
                "question_number": (self.session.current_index + 1) if q else 0,
                "total_questions": self.session.total_questions,
                "reason": reason,
            },
        )

    def _init_active_record(self, q: QuizQuestion, *, status: str) -> ActiveQuizRecord:
        record = ActiveQuizRecord(
            question_id=q.id,
            question=q.question_text,
            correct_answer=q.correct_answer_text,
            explanation=q.explanation,
            user_answer=None,
            status=status,
        )
        self.session.active_record = record
        return record

    def on_question_tts_completed(
        self,
        now_ts: Optional[float] = None,
        turn_id: int = 1,
    ) -> Optional[QuizEvent]:
        """Transition AI_SPEAKING_QUESTION -> WAITING_FOR_USER strictly after question TTS finishes."""
        if not self.session.is_active:
            return None
        if self.session.conversation_state not in (
            QuizConversationState.AI_SPEAKING_QUESTION,
            QuizConversationState.GENERATING_QUESTION,
            QuizConversationState.AI_RESPONDING,
        ):
            return None

        self.session.state = QuizSessionState.WAITING_FOR_ANSWER
        self.session.question_waiting_since_ts = now_ts if now_ts is not None else time.perf_counter()
        self.session.silence_stage = 0
        if self.session.active_record is not None:
            self.session.active_record.status = "waiting_for_user"
        return self.transition_conversation_state(
            QuizConversationState.WAITING_FOR_USER,
            reason="tts_completed",
            turn_id=turn_id,
            emotion="curious",
        )

    def on_user_speech_started(self, turn_id: int = 1) -> Optional[QuizEvent]:
        """Mark USER_SPEAKING when VAD detects speech during waiting or barge-in."""
        if not self.session.is_active:
            return None
        q = self.session.current_question
        if q is not None and q.id in self.session.answered_question_ids:
            return None
        if self.session.conversation_state in (
            QuizConversationState.WAITING_FOR_USER,
            QuizConversationState.AI_SPEAKING_QUESTION,
            QuizConversationState.AI_RESPONDING,
        ):
            self.session.state = QuizSessionState.WAITING_FOR_ANSWER
            self.session.question_waiting_since_ts = time.perf_counter()
            return self.transition_conversation_state(
                QuizConversationState.USER_SPEAKING,
                reason="vad_speech_started",
                turn_id=turn_id,
                emotion="curious",
            )
        return None

    def can_proactively_invite(
        self,
        current_ts: Optional[float] = None,
        is_paused: bool = False,
        is_planning_active: bool = False,
        is_serious_context: bool = False,
    ) -> bool:
        """Check whether the AI can proactively invite the user to play a quiz."""
        if is_paused or is_planning_active or is_serious_context:
            return False
        if self.session.is_active:
            return False
        if self.user_rejected_invitation:
            return False
        if self.unsolicited_invitations_count >= self.max_unsolicited_invitations:
            return False

        now = current_ts if current_ts is not None else time.perf_counter()
        if self.last_invitation_ts > 0.0 and (now - self.last_invitation_ts) < self.invitation_cooldown:
            return False

        return True

    def create_proactive_invitation(
        self,
        turn_id: int = 1,
        destination: Optional[str] = None,
        topic: Optional[str] = None,
        current_ts: Optional[float] = None,
    ) -> QuizTurnOutput:
        """Initiate a playful quiz invitation."""
        now = current_ts if current_ts is not None else time.perf_counter()
        self.last_invitation_ts = now
        self.unsolicited_invitations_count += 1

        category = QuizCategory.FOOD_QUIZ if topic == "food" else (
            QuizCategory.GUESS_THE_PLACE if topic == "attractions" else QuizCategory.TRAVEL_QUIZ
        )
        self.session = QuizSession(
            state=QuizSessionState.WAITING_FOR_ACCEPTANCE,
            conversation_state=QuizConversationState.WAITING_FOR_USER,
            category=category,
            difficulty=QuizDifficulty.EASY,
            destination=destination,
            question_waiting_since_ts=now,
        )

        dest_label = f"về {destination}" if destination else "du lịch thú vị"
        spoken = (
            f"À này, nhân tiện đang nói chuyện vui {dest_label}, "
            f"{self.persona_name} có trò đố vui {category.display_name} ngắn gọn 3 câu cực cuốn nè! "
            f"Bạn có muốn thử tài thổ địa cùng {self.persona_name} không?"
        )
        self.session.last_spoken_question_text = spoken

        ev = QuizEvent(
            event=QuizEventType.QUIZ_INVITATION,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="playful",
            data={
                "category": category.value,
                "category_name": category.display_name,
                "difficulty": self.session.difficulty.value,
                "destination": destination or "Việt Nam",
                "total_questions": self.default_quiz_length,
                "message": spoken,
                "scoring": self.scoring.to_dict(),
            },
        )
        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion="playful",
            events=[ev],
            is_question_turn=True,
        )

    def start_quiz(
        self,
        turn_id: int = 1,
        category: Optional[QuizCategory] = None,
        difficulty: Optional[QuizDifficulty] = None,
        destination: Optional[str] = None,
        num_questions: Optional[int] = None,
        wait_for_tts: bool = False,
    ) -> QuizTurnOutput:
        """Start a new quiz session and ask ONLY the first question (never reveal answer)."""
        cat = category or (self.session.category if self.session else QuizCategory.TRAVEL_QUIZ)
        diff = difficulty or (self.session.difficulty if self.session else QuizDifficulty.EASY)
        dest = destination or (self.session.destination if self.session else None)
        q_count = num_questions or self.default_quiz_length

        self.paused_session = None
        self.paused_scoring_snapshot = None

        self.transition_conversation_state(
            QuizConversationState.GENERATING_QUESTION,
            reason="start_quiz",
            turn_id=turn_id,
            emotion="excited",
        )

        questions = self.generator.generate_questions(
            count=q_count,
            category=cat,
            difficulty=diff,
            destination=dest,
        )
        self.scoring.reset_session_score()
        initial_state = QuizSessionState.ASKING if wait_for_tts else QuizSessionState.WAITING_FOR_ANSWER
        target_conv = (
            QuizConversationState.AI_SPEAKING_QUESTION
            if wait_for_tts
            else QuizConversationState.WAITING_FOR_USER
        )
        self.session = QuizSession(
            state=initial_state,
            conversation_state=QuizConversationState.GENERATING_QUESTION,
            category=cat,
            difficulty=diff,
            destination=dest,
            questions=questions,
            current_index=0,
            hint_used_for_current=False,
            question_waiting_since_ts=0.0 if wait_for_tts else time.perf_counter(),
        )

        first_q = self.session.current_question
        assert first_q is not None
        self._init_active_record(
            first_q,
            status="speaking_question" if wait_for_tts else "waiting_for_user",
        )

        opts_speech = " ".join(first_q.options) if first_q.options else ""
        spoken = (
            f"Tuyệt vời, bắt đầu thử thách {cat.display_name} ngay nhé! "
            f"Câu số 1: {first_q.question_text} {opts_speech}"
        ).strip()
        self.session.last_spoken_question_text = spoken

        state_ev = self.transition_conversation_state(
            target_conv,
            reason="question_ready",
            turn_id=turn_id,
            emotion="curious",
        )

        started_ev = QuizEvent(
            event=QuizEventType.QUIZ_STARTED,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="excited",
            data={
                "category": cat.value,
                "category_name": cat.display_name,
                "difficulty": diff.value,
                "total_questions": len(questions),
                "scoring": self.scoring.to_dict(),
            },
        )
        question_ev = QuizEvent(
            event=QuizEventType.QUIZ_QUESTION,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="curious",
            data={
                **first_q.to_public_dict(1, len(questions)),
                "scoring": self.scoring.to_dict(),
            },
        )

        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion="curious",
            events=[started_ev, question_ev, state_ev],
            is_question_turn=True,
        )

    def reject_invitation(self, turn_id: int = 1) -> QuizTurnOutput:
        """Handle user declining a quiz invitation gracefully."""
        self.user_rejected_invitation = True
        session_id = self.session.session_id
        self.session.state = QuizSessionState.CANCELLED
        state_ev = self.transition_conversation_state(
            QuizConversationState.IDLE,
            reason="user_declined",
            turn_id=turn_id,
            emotion="calm",
        )

        spoken = (
            f"Oke bạn nha, khi nào có hứng chơi đố vui thì cứ bảo {self.persona_name} một tiếng nhé! "
            f"Giờ mình tiếp tục câu chuyện du lịch của bạn thôi nè."
        )
        ev = QuizEvent(
            event=QuizEventType.QUIZ_CANCELLED,
            session_id=session_id,
            turn_id=turn_id,
            emotion="calm",
            data={
                "reason": "user_declined",
                "message": spoken,
                "scoring": self.scoring.to_dict(),
            },
        )
        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion="calm",
            events=[ev, state_ev],
        )

    def give_hint(self, turn_id: int = 1) -> QuizTurnOutput:
        """Provide a playful hint for the active question without revealing the answer."""
        q = self.session.current_question
        if not q:
            return QuizTurnOutput(handled=False)

        self.session.hint_used_for_current = True
        self.session.silence_stage = max(self.session.silence_stage, 2)
        self.session.question_waiting_since_ts = time.perf_counter()
        spoken = f"Bật mí nhỏ cho bạn nè: {q.hint} Bạn đoán ra đáp án nào chưa?"
        emotion = "surprised" if q.difficulty == QuizDifficulty.HARD else "playful"

        ev = QuizEvent(
            event=QuizEventType.QUIZ_HINT,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion=emotion,
            data={
                "question_id": q.id,
                "question_number": self.session.current_index + 1,
                "hint": q.hint,
                "scoring": self.scoring.to_dict(),
            },
        )
        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion=emotion,
            events=[ev],
            is_silence_nudge=True,
        )

    def skip_question(
        self,
        turn_id: int = 1,
        *,
        auto_advance: bool = True,
        wait_for_tts: Optional[bool] = None,
    ) -> QuizTurnOutput:
        """Skip the current question, share the answer briefly, and optionally advance later."""
        q = self.session.current_question
        if not q:
            return QuizTurnOutput(handled=False)

        self.scoring.current_streak = 0
        self.session.answered_question_ids.add(q.id)
        if self.session.active_record is not None:
            self.session.active_record.user_answer = "[skipped]"
            self.session.active_record.status = "skipped"
        ans_info = f"Đáp án của câu vừa rồi là {q.correct_answer_text}. {q.explanation}"
        prefix_speech = f"Không sao hết nè, mình bỏ qua câu này nhé! {ans_info}"

        if not auto_advance:
            state_ev = self.transition_conversation_state(
                QuizConversationState.AI_RESPONDING,
                reason="skip_question_feedback",
                turn_id=turn_id,
                emotion="playful",
            )
            has_next = (self.session.current_index + 1) < self.session.total_questions
            return QuizTurnOutput(
                handled=True,
                spoken_text=prefix_speech,
                emotion="playful",
                events=[state_ev],
                is_feedback_turn=True,
                has_next_question=has_next,
            )

        return self._advance_to_next_or_complete(
            turn_id=turn_id,
            prefix_speech=prefix_speech,
            prefix_events=[],
            base_emotion="playful",
            wait_for_tts=bool(wait_for_tts) if wait_for_tts is not None else False,
        )

    def cancel_quiz(
        self,
        turn_id: int = 1,
        reason: str = "user_ended",
        save_for_resume: bool = True,
    ) -> QuizTurnOutput:
        """End the active quiz session immediately, preserving snapshot for optional resume."""
        session_id = self.session.session_id
        can_save = (
            save_for_resume
            and self.session.questions
            and self.session.current_question is not None
            and self.session.state != QuizSessionState.COMPLETED
            and len(self.session.answered_question_ids) < self.session.total_questions
        )
        if can_save:
            self.paused_session = deepcopy(self.session)
            self.paused_scoring_snapshot = self.scoring.to_dict()
        else:
            self.paused_session = None
            self.paused_scoring_snapshot = None

        self.session.state = QuizSessionState.CANCELLED
        state_ev = self.transition_conversation_state(
            QuizConversationState.IDLE,
            reason=reason,
            turn_id=turn_id,
            emotion="happy",
        )

        spoken = (
            f"Oke nè, chúng mình tạm dừng trò chơi đố vui tại đây nha! "
            f"Bạn đã ghi được {self.scoring.session_score} điểm. Cần tư vấn lịch trình hay món ngon nào cứ nói {self.persona_name} nhé!"
        )
        ev = QuizEvent(
            event=QuizEventType.QUIZ_CANCELLED,
            session_id=session_id,
            turn_id=turn_id,
            emotion="happy",
            data={
                "reason": reason,
                "message": spoken,
                "can_resume": self.can_resume,
                "scoring": self.scoring.to_dict(),
            },
        )
        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion="happy",
            events=[ev, state_ev],
        )

    def resume_quiz(self, turn_id: int = 1, *, wait_for_tts: bool = False) -> QuizTurnOutput:
        """Resume a previously exited quiz session without losing score or current question."""
        if not self.can_resume or self.paused_session is None:
            return self.start_quiz(turn_id=turn_id, wait_for_tts=wait_for_tts)

        restored = deepcopy(self.paused_session)
        snap = dict(self.paused_scoring_snapshot or {})
        self.paused_session = None
        self.paused_scoring_snapshot = None

        # Ensure index points to an unanswered question
        while (
            restored.current_question is not None
            and restored.current_question.id in restored.answered_question_ids
        ):
            restored.current_index += 1

        if restored.current_question is None:
            return self.start_quiz(turn_id=turn_id, wait_for_tts=wait_for_tts)

        self.session = restored
        self.scoring.session_score = int(snap.get("session_score", self.scoring.session_score))
        self.scoring.current_streak = int(snap.get("current_streak", self.scoring.current_streak))
        self.scoring.best_streak = max(self.scoring.best_streak, int(snap.get("best_streak", 0)))
        self.scoring.correct_count = int(snap.get("correct_count", self.scoring.correct_count))
        self.scoring.questions_answered = int(snap.get("questions_answered", self.scoring.questions_answered))
        self.scoring.total_score = max(self.scoring.total_score, int(snap.get("total_score", 0)))

        self.session.state = QuizSessionState.ASKING if wait_for_tts else QuizSessionState.WAITING_FOR_ANSWER
        self.session.silence_stage = 0
        self.session.question_waiting_since_ts = 0.0 if wait_for_tts else time.perf_counter()

        q = self.session.current_question
        assert q is not None
        self._init_active_record(
            q,
            status="speaking_question" if wait_for_tts else "waiting_for_user",
        )
        q_num = self.session.current_index + 1
        opts_speech = " ".join(q.options) if q.options else ""
        spoken = f"Mình chơi tiếp ván đố vui nhé! Câu số {q_num}: {q.question_text} {opts_speech}".strip()
        self.session.last_spoken_question_text = spoken

        target_conv = (
            QuizConversationState.AI_SPEAKING_QUESTION
            if wait_for_tts
            else QuizConversationState.WAITING_FOR_USER
        )
        state_ev = self.transition_conversation_state(
            target_conv,
            reason="resume_quiz",
            turn_id=turn_id,
            emotion="curious",
        )
        started_ev = QuizEvent(
            event=QuizEventType.QUIZ_STARTED,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="excited",
            data={
                "category": self.session.category.value,
                "category_name": self.session.category.display_name,
                "difficulty": self.session.difficulty.value,
                "total_questions": self.session.total_questions,
                "resumed": True,
                "scoring": self.scoring.to_dict(),
            },
        )
        q_ev = QuizEvent(
            event=QuizEventType.QUIZ_QUESTION,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="curious",
            data={
                **q.to_public_dict(q_num, self.session.total_questions),
                "scoring": self.scoring.to_dict(),
            },
        )
        return QuizTurnOutput(
            handled=True,
            spoken_text=spoken,
            emotion="curious",
            events=[started_ev, q_ev, state_ev],
            is_question_turn=True,
        )

    def submit_answer(
        self,
        user_answer: str,
        turn_id: int = 1,
        *,
        stt_confidence: Optional[float] = None,
        auto_advance: bool = True,
        semantic_result: Optional[Dict[str, Any]] = None,
        wait_for_tts: Optional[bool] = None,
        _from_async_eval: bool = False,
    ) -> QuizTurnOutput:
        """Evaluate user's spoken/typed answer, enforce guards, update score, and respond."""
        q = self.session.current_question
        clean_answer = (user_answer or "").strip()
        if not q or not clean_answer:
            return QuizTurnOutput(handled=False)

        # Prevent duplicate evaluation for the same question or while AI is already answering
        blocked_states = (
            (QuizConversationState.AI_RESPONDING, QuizConversationState.QUESTION_COMPLETED)
            if _from_async_eval
            else (
                QuizConversationState.PROCESSING_ANSWER,
                QuizConversationState.AI_RESPONDING,
                QuizConversationState.QUESTION_COMPLETED,
            )
        )
        if q.id in self.session.answered_question_ids or self.session.conversation_state in blocked_states:
            logger.info("⏭️ [Quiz Dedup] Bỏ qua câu trả lời trùng lặp cho %s: '%s'", q.id, clean_answer)
            return QuizTurnOutput(handled=False)

        if self.session.conversation_state != QuizConversationState.PROCESSING_ANSWER:
            self.transition_conversation_state(
                QuizConversationState.PROCESSING_ANSWER,
                reason="evaluating_answer",
                turn_id=turn_id,
                emotion="curious",
            )
        self.session.state = QuizSessionState.EVALUATING

        # Determine verdict (from Gemini semantic evaluator if provided, else local evaluator)
        clarify_reason: Optional[str] = None
        custom_feedback = ""
        is_correct = False
        matched = clean_answer

        if semantic_result is not None:
            sem_verdict = str(semantic_result.get("verdict") or "").strip().lower()
            custom_feedback = str(semantic_result.get("feedback") or "").strip()
            if sem_verdict in ("incomplete", "clarify"):
                clarify_reason = sem_verdict
            else:
                is_correct = bool(semantic_result.get("is_correct")) or sem_verdict == "correct"
                matched = q.correct_answer_text if is_correct else clean_answer
        else:
            verdict, matched_val, _ = AnswerEvaluator.classify_answer_local(
                q,
                clean_answer,
                stt_confidence=stt_confidence,
            )
            matched = matched_val
            if verdict in (AnswerVerdict.CLARIFY, AnswerVerdict.INCOMPLETE):
                clarify_reason = verdict.value
            elif verdict == AnswerVerdict.CORRECT:
                is_correct = True

        # Ask for clarification without exposing correct_answer or consuming the question
        if clarify_reason is not None:
            self.session.state = QuizSessionState.WAITING_FOR_ANSWER
            self.session.question_waiting_since_ts = time.perf_counter()
            if self.session.active_record is not None:
                self.session.active_record.status = "waiting_for_user"
            if custom_feedback and q.correct_answer_text.lower() not in custom_feedback.lower():
                clarify_speech = custom_feedback
            elif clarify_reason == "incomplete":
                clarify_speech = (
                    "Hình như bạn đang ngập ngừng chưa nói hết câu nè. "
                    "Bạn thử chốt đáp án hoặc chọn phương án A, B, C, D nha!"
                )
            else:
                clarify_speech = (
                    "Mình nghe chưa thật sự rõ câu trả lời vừa rồi của bạn. "
                    "Bạn nói lại rõ hơn một chút giúp mình nhé!"
                )

            clarify_ev = QuizEvent(
                event=QuizEventType.QUIZ_CLARIFICATION,
                session_id=self.session.session_id,
                turn_id=turn_id,
                emotion="curious",
                data={
                    "question_id": q.id,
                    "reason": clarify_reason,
                    "message": clarify_speech,
                    "scoring": self.scoring.to_dict(),
                },
            )
            target_after_clarify = (
                QuizConversationState.AI_RESPONDING
                if wait_for_tts
                else QuizConversationState.WAITING_FOR_USER
            )
            state_ev = self.transition_conversation_state(
                target_after_clarify,
                reason=f"clarify_{clarify_reason}",
                turn_id=turn_id,
                emotion="curious",
            )
            return QuizTurnOutput(
                handled=True,
                spoken_text=clarify_speech,
                emotion="curious",
                events=[clarify_ev, state_ev],
                requires_clarification=True,
            )

        # Finalize evaluation for this question
        self.session.answered_question_ids.add(q.id)
        if self.session.active_record is None or self.session.active_record.question_id != q.id:
            self._init_active_record(q, status="answered")
        if self.session.active_record is not None:
            self.session.active_record.user_answer = clean_answer
            self.session.active_record.status = "answered"

        base_pts, bonus_pts = self.scoring.record_answer(is_correct)
        total_earned = base_pts + bonus_pts

        self.session.state = QuizSessionState.SHOWING_RESULT
        q_num = self.session.current_index + 1

        if is_correct:
            result_emotion = "excited"
            streak_msg = f" Chuỗi {self.scoring.current_streak} câu đúng liên tiếp, thưởng thêm {bonus_pts} điểm!" if bonus_pts > 0 else ""
            if custom_feedback:
                feedback_speech = f"{custom_feedback} Bạn nhận được {total_earned} điểm.{streak_msg} {q.explanation}".strip()
            else:
                praise_pool = [
                    f"Chuẩn không cần chỉnh luôn! Bạn nhận được {total_earned} điểm.{streak_msg}",
                    f"Xuất sắc quá bạn ơi! Đúng chuẩn thổ địa rồi, cộng {total_earned} điểm nha!{streak_msg}",
                    f"Đỉnh của chóp! Chính xác luôn, {self.persona_name} cộng ngay {total_earned} điểm cho bạn nè!{streak_msg}",
                ]
                feedback_speech = f"{random.choice(praise_pool)} {q.explanation}"
        else:
            # Never mock or humiliate users for incorrect answers
            result_emotion = random.choice(["playful", "empathetic"])
            encourage_pool = [
                f"Suýt chút nữa là đúng rồi nè! Đáp án chính xác là {q.correct_answer_text} cơ.",
                f"Câu này hơi lắt léo một xíu hen! Đáp án đúng là {q.correct_answer_text} bạn nha.",
                f"Tiếc quá, lệch một tẹo thôi! Câu trả lời đúng là {q.correct_answer_text} nhé.",
            ]
            feedback_speech = f"{random.choice(encourage_pool)} {q.explanation}"

        result_ev = QuizEvent(
            event=QuizEventType.QUIZ_ANSWER_RESULT,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion=result_emotion,
            data={
                "question_id": q.id,
                "question_number": q_num,
                "total_questions": self.session.total_questions,
                "user_answer": clean_answer,
                "matched_answer": matched,
                "is_correct": is_correct,
                "correct_option": q.correct_option,
                "correct_answer_text": q.correct_answer_text,
                "points_earned": total_earned,
                "base_points": base_pts,
                "bonus_points": bonus_pts,
                "explanation": q.explanation,
                "scoring": self.scoring.to_dict(),
            },
        )
        explanation_ev = QuizEvent(
            event=QuizEventType.QUIZ_EXPLANATION,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="calm",
            data={
                "question_id": q.id,
                "question_number": q_num,
                "explanation": q.explanation,
                "correct_answer_text": q.correct_answer_text,
            },
        )

        if not auto_advance:
            state_ev = self.transition_conversation_state(
                QuizConversationState.AI_RESPONDING,
                reason="feedback_ready",
                turn_id=turn_id,
                emotion=result_emotion,
            )
            has_next = (self.session.current_index + 1) < self.session.total_questions
            return QuizTurnOutput(
                handled=True,
                spoken_text=feedback_speech,
                emotion=result_emotion,
                events=[result_ev, explanation_ev, state_ev],
                is_feedback_turn=True,
                has_next_question=has_next,
            )

        return self._advance_to_next_or_complete(
            turn_id=turn_id,
            prefix_speech=feedback_speech,
            prefix_events=[result_ev, explanation_ev],
            base_emotion=result_emotion,
            wait_for_tts=bool(wait_for_tts) if wait_for_tts is not None else False,
        )

    async def evaluate_and_submit_answer_async(
        self,
        user_answer: str,
        turn_id: int = 1,
        *,
        stt_confidence: Optional[float] = None,
        rag_client: Optional[Any] = None,
        auto_advance: bool = False,
        wait_for_tts: Optional[bool] = True,
        on_state_event: Optional[Callable[[QuizEvent], Awaitable[None]]] = None,
    ) -> QuizTurnOutput:
        """Hybrid fast local + Gemini semantic evaluation for natural Vietnamese voice answers."""
        q = self.session.current_question
        clean = (user_answer or "").strip()
        if not q or not clean:
            return QuizTurnOutput(handled=False)

        if q.id in self.session.answered_question_ids or self.session.conversation_state in (
            QuizConversationState.PROCESSING_ANSWER,
            QuizConversationState.AI_RESPONDING,
            QuizConversationState.QUESTION_COMPLETED,
        ):
            logger.info("⏭️ [Quiz Async Dedup] Bỏ qua câu trả lời trùng lặp cho %s: '%s'", q.id, clean)
            return QuizTurnOutput(handled=False)

        proc_ev = self.transition_conversation_state(
            QuizConversationState.PROCESSING_ANSWER,
            reason="stt_final_received",
            turn_id=turn_id,
            emotion="curious",
        )
        if on_state_event is not None:
            await on_state_event(proc_ev)

        try:
            verdict, _, needs_llm = AnswerEvaluator.classify_answer_local(
                q,
                clean,
                stt_confidence=stt_confidence,
            )
            semantic_result: Optional[Dict[str, Any]] = None
            if needs_llm and rag_client is not None and hasattr(rag_client, "evaluate_quiz_answer"):
                try:
                    semantic_result = await rag_client.evaluate_quiz_answer(
                        question=q.question_text,
                        correct_answer=q.correct_answer_text,
                        explanation=q.explanation,
                        user_answer=clean,
                        options=q.options,
                        accepted_aliases=q.accepted_aliases,
                        stt_confidence=stt_confidence,
                    )
                except Exception as exc:
                    logger.warning("⚠️ Semantic quiz eval lỗi (%s), dùng chấm điểm cục bộ.", exc)
                    semantic_result = None

            out = self.submit_answer(
                user_answer=clean,
                turn_id=turn_id,
                stt_confidence=stt_confidence,
                auto_advance=auto_advance,
                semantic_result=semantic_result,
                wait_for_tts=wait_for_tts,
                _from_async_eval=True,
            )
            if not out.handled and self.session.conversation_state == QuizConversationState.PROCESSING_ANSWER:
                self.session.state = QuizSessionState.WAITING_FOR_ANSWER
                wait_ev = self.transition_conversation_state(
                    QuizConversationState.WAITING_FOR_USER,
                    reason="eval_recovery",
                    turn_id=turn_id,
                    emotion="curious",
                )
                if on_state_event is not None:
                    await on_state_event(wait_ev)
            return out
        except Exception as exc:
            logger.error("❌ Lỗi evaluate_and_submit_answer_async: %s", exc, exc_info=True)
            if self.session.conversation_state == QuizConversationState.PROCESSING_ANSWER:
                self.session.state = QuizSessionState.WAITING_FOR_ANSWER
                wait_ev = self.transition_conversation_state(
                    QuizConversationState.WAITING_FOR_USER,
                    reason="eval_recovery",
                    turn_id=turn_id,
                    emotion="curious",
                )
                if on_state_event is not None:
                    await on_state_event(wait_ev)
            return QuizTurnOutput(handled=False)

    def advance_after_feedback(
        self,
        turn_id: int = 1,
        *,
        wait_for_tts: bool = True,
    ) -> QuizTurnOutput:
        """Advance cleanly to the next question or completion summary after feedback TTS."""
        completed_ev = self.transition_conversation_state(
            QuizConversationState.QUESTION_COMPLETED,
            reason="feedback_completed",
            turn_id=turn_id,
            emotion="happy",
        )
        return self._advance_to_next_or_complete(
            turn_id=turn_id,
            prefix_speech="",
            prefix_events=[completed_ev],
            base_emotion="curious",
            wait_for_tts=wait_for_tts,
        )

    def _advance_to_next_or_complete(
        self,
        turn_id: int,
        prefix_speech: str,
        prefix_events: List[QuizEvent],
        base_emotion: str,
        wait_for_tts: bool = False,
    ) -> QuizTurnOutput:
        next_idx = self.session.current_index + 1
        events = list(prefix_events)

        if next_idx < self.session.total_questions:
            self.session.state = QuizSessionState.NEXT_QUESTION
            self.session.current_index = next_idx
            self.session.hint_used_for_current = False
            self.session.silence_stage = 0
            self.transition_conversation_state(
                QuizConversationState.GENERATING_QUESTION,
                reason="prepare_next_question",
                turn_id=turn_id,
                emotion="curious",
            )
            next_q = self.session.current_question
            assert next_q is not None
            self.session.state = QuizSessionState.ASKING if wait_for_tts else QuizSessionState.WAITING_FOR_ANSWER
            self.session.question_waiting_since_ts = 0.0 if wait_for_tts else time.perf_counter()
            self._init_active_record(
                next_q,
                status="speaking_question" if wait_for_tts else "waiting_for_user",
            )

            q_num = next_idx + 1
            opts_speech = " ".join(next_q.options) if next_q.options else ""
            next_speech = f"Câu tiếp theo, câu số {q_num}: {next_q.question_text} {opts_speech}".strip()
            full_speech = f"{prefix_speech} {next_speech}".strip()
            self.session.last_spoken_question_text = next_speech

            next_ev = QuizEvent(
                event=QuizEventType.QUIZ_NEXT_QUESTION,
                session_id=self.session.session_id,
                turn_id=turn_id,
                emotion="curious",
                data={
                    "next_question_number": q_num,
                    "total_questions": self.session.total_questions,
                },
            )
            q_ev = QuizEvent(
                event=QuizEventType.QUIZ_QUESTION,
                session_id=self.session.session_id,
                turn_id=turn_id,
                emotion="curious",
                data={
                    **next_q.to_public_dict(q_num, self.session.total_questions),
                    "scoring": self.scoring.to_dict(),
                },
            )
            target_conv = (
                QuizConversationState.AI_SPEAKING_QUESTION
                if wait_for_tts
                else QuizConversationState.WAITING_FOR_USER
            )
            state_ev = self.transition_conversation_state(
                target_conv,
                reason="next_question_ready",
                turn_id=turn_id,
                emotion="curious",
            )
            events.extend([next_ev, q_ev, state_ev])
            return QuizTurnOutput(
                handled=True,
                spoken_text=full_speech,
                emotion=base_emotion,
                events=events,
                is_question_turn=True,
            )

        # Completed all questions in the quiz
        self.session.state = QuizSessionState.COMPLETED
        self.paused_session = None
        self.paused_scoring_snapshot = None
        summary_speech = (
            f"Chúc mừng bạn đã hoàn thành vòng đố vui! "
            f"Bạn trả lời đúng {self.scoring.correct_count} trên {self.session.total_questions} câu, "
            f"đạt {self.scoring.session_score} điểm và giữ danh hiệu {self.scoring.traveler_level}. "
            f"Khi nào muốn chơi tiếp hay khám phá địa điểm nào cứ bảo {self.persona_name} nha!"
        )
        full_speech = f"{prefix_speech} {summary_speech}".strip()

        comp_ev = QuizEvent(
            event=QuizEventType.QUIZ_COMPLETED,
            session_id=self.session.session_id,
            turn_id=turn_id,
            emotion="happy",
            data={
                "category": self.session.category.value,
                "category_name": self.session.category.display_name,
                "total_questions": self.session.total_questions,
                "correct_count": self.scoring.correct_count,
                "session_score": self.scoring.session_score,
                "total_score": self.scoring.total_score,
                "traveler_level": self.scoring.traveler_level,
                "message": summary_speech,
                "scoring": self.scoring.to_dict(),
            },
        )
        idle_ev = self.transition_conversation_state(
            QuizConversationState.IDLE,
            reason="quiz_completed",
            turn_id=turn_id,
            emotion="happy",
        )
        events.extend([comp_ev, idle_ev])
        return QuizTurnOutput(
            handled=True,
            spoken_text=full_speech,
            emotion="happy",
            events=events,
        )

    def check_quiz_silence(
        self,
        now_ts: Optional[float] = None,
        remind_after_seconds: float = 10.0,
        hint_offer_after_seconds: float = 22.0,
        turn_id: int = 1,
    ) -> Optional[QuizTurnOutput]:
        """Adaptive silence handling during an unanswered quiz question (never reveals answer)."""
        if not self.session.is_active:
            return None
        if self.session.conversation_state != QuizConversationState.WAITING_FOR_USER:
            return None
        q = self.session.current_question
        if q is None or q.id in self.session.answered_question_ids:
            return None
        if self.session.question_waiting_since_ts <= 0.0:
            return None

        now = now_ts if now_ts is not None else time.perf_counter()
        elapsed = max(0.0, now - self.session.question_waiting_since_ts)

        if self.session.silence_stage == 0 and elapsed >= remind_after_seconds:
            self.session.silence_stage = 1
            reminder = (
                f"Bạn đang suy nghĩ câu vừa rồi đúng không nè? "
                f"Mình nhắc nhẹ lại nhé: {q.question_text} Bạn cứ nói đáp án tự nhiên nha!"
            )
            ev = QuizEvent(
                event=QuizEventType.QUIZ_SILENCE_REMINDER,
                session_id=self.session.session_id,
                turn_id=turn_id,
                emotion="curious",
                data={
                    "question_id": q.id,
                    "stage": 1,
                    "offer_hint": False,
                    "message": reminder,
                },
            )
            return QuizTurnOutput(
                handled=True,
                spoken_text=reminder,
                emotion="curious",
                events=[ev],
                is_silence_nudge=True,
            )

        if self.session.silence_stage == 1 and elapsed >= hint_offer_after_seconds:
            self.session.silence_stage = 2
            offer = (
                f"Câu này hơi đắn đo một xíu hen! "
                f"Nếu muốn {self.persona_name} bật mí gợi ý nhỏ thì cứ nói 'gợi ý' hoặc nói 'bỏ qua' nếu muốn đổi câu nha!"
            )
            ev = QuizEvent(
                event=QuizEventType.QUIZ_SILENCE_REMINDER,
                session_id=self.session.session_id,
                turn_id=turn_id,
                emotion="playful",
                data={
                    "question_id": q.id,
                    "stage": 2,
                    "offer_hint": True,
                    "message": offer,
                },
            )
            return QuizTurnOutput(
                handled=True,
                spoken_text=offer,
                emotion="playful",
                events=[ev],
                is_silence_nudge=True,
            )

        return None

    def handle_user_utterance(
        self,
        user_text: str,
        turn_id: int = 1,
        active_destination: Optional[str] = None,
        *,
        stt_confidence: Optional[float] = None,
        wait_for_tts: bool = False,
        auto_advance: bool = True,
    ) -> QuizTurnOutput:
        """Process a spoken or typed user utterance if it triggers or interacts with a quiz."""
        clean = (user_text or "").strip()
        if not clean:
            return QuizTurnOutput(handled=False)

        cmd = AnswerEvaluator.detect_quiz_command(clean, self.session.state)

        if cmd == "resume_quiz":
            return self.resume_quiz(turn_id=turn_id, wait_for_tts=wait_for_tts)

        if cmd == "start_quiz":
            cat = AnswerEvaluator.infer_requested_category(clean) or QuizCategory.TRAVEL_QUIZ
            diff = AnswerEvaluator.infer_requested_difficulty(clean) or QuizDifficulty.EASY
            return self.start_quiz(
                turn_id=turn_id,
                category=cat,
                difficulty=diff,
                destination=active_destination,
                wait_for_tts=wait_for_tts,
            )

        if cmd == "accept_quiz":
            return self.start_quiz(
                turn_id=turn_id,
                category=self.session.category,
                difficulty=self.session.difficulty,
                destination=self.session.destination or active_destination,
                wait_for_tts=wait_for_tts,
            )

        if cmd == "reject_quiz":
            return self.reject_invitation(turn_id=turn_id)

        if cmd == "request_hint":
            return self.give_hint(turn_id=turn_id)

        if cmd == "skip_question":
            return self.skip_question(
                turn_id=turn_id,
                auto_advance=auto_advance,
                wait_for_tts=wait_for_tts,
            )

        if cmd == "end_quiz":
            return self.cancel_quiz(turn_id=turn_id, reason="user_voice_stop")

        # If currently waiting for answer, evaluate the utterance unless it's clearly an unrelated trip creation command
        if self.session.state in (QuizSessionState.ASKING, QuizSessionState.WAITING_FOR_ANSWER):
            low = clean.lower()
            if any(w in low for w in ["tạo lịch trình", "lên lịch trình", "lập lịch trình"]):
                # User pivoted to trip creation -> cleanly cancel quiz and let normal pipeline handle trip generation
                self.session.state = QuizSessionState.CANCELLED
                self.transition_conversation_state(
                    QuizConversationState.IDLE,
                    reason="pivoted_to_trip_planning",
                    turn_id=turn_id,
                    emotion="happy",
                )
                return QuizTurnOutput(handled=False)
            return self.submit_answer(
                user_answer=clean,
                turn_id=turn_id,
                stt_confidence=stt_confidence,
                auto_advance=auto_advance,
                wait_for_tts=wait_for_tts,
            )

        return QuizTurnOutput(handled=False)

    def handle_data_command(
        self,
        payload: Dict[str, Any],
        turn_id: int = 1,
        active_destination: Optional[str] = None,
        *,
        wait_for_tts: bool = False,
        auto_advance: bool = True,
    ) -> QuizTurnOutput:
        """Process explicit structured quiz commands sent from Flutter UI buttons."""
        action = (payload.get("action") or payload.get("command") or "").strip().lower()

        if action == "resume_quiz":
            return self.resume_quiz(turn_id=turn_id, wait_for_tts=wait_for_tts)

        if action == "start_quiz":
            raw_cat = (payload.get("category") or "").strip().upper()
            raw_diff = (payload.get("difficulty") or "").strip().upper()
            cat = QuizCategory(raw_cat) if raw_cat in QuizCategory.__members__ else QuizCategory.TRAVEL_QUIZ
            diff = QuizDifficulty(raw_diff) if raw_diff in QuizDifficulty.__members__ else QuizDifficulty.EASY
            dest = payload.get("destination") or active_destination
            return self.start_quiz(
                turn_id=turn_id,
                category=cat,
                difficulty=diff,
                destination=dest,
                wait_for_tts=wait_for_tts,
            )

        if action == "accept_quiz":
            return self.start_quiz(
                turn_id=turn_id,
                category=self.session.category,
                difficulty=self.session.difficulty,
                destination=self.session.destination or active_destination,
                wait_for_tts=wait_for_tts,
            )

        if action == "reject_quiz":
            return self.reject_invitation(turn_id=turn_id)

        if action == "answer_quiz":
            ans = str(payload.get("answer") or "").strip()
            return self.submit_answer(
                user_answer=ans,
                turn_id=turn_id,
                auto_advance=auto_advance,
                wait_for_tts=wait_for_tts,
            )

        if action == "request_hint":
            return self.give_hint(turn_id=turn_id)

        if action in ("skip_question", "next_question"):
            return self.skip_question(
                turn_id=turn_id,
                auto_advance=auto_advance,
                wait_for_tts=wait_for_tts,
            )

        if action in ("end_quiz", "cancel_quiz", "exit_quiz"):
            return self.cancel_quiz(turn_id=turn_id, reason="user_ui_exit")

        return QuizTurnOutput(handled=False)
