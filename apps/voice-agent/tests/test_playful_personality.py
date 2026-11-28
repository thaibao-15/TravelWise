"""Unit tests for Phase 3: Playful Personality, Humor Gating, and Anti-Robotic Filtering."""

import unittest
from personality import CompanionTone, PersonalityConfig, PersonalityEngine


class TestPlayfulPersonality(unittest.TestCase):
    """Test suite ensuring playful, witty companion personality and context-aware behavior."""

    def setUp(self):
        self.engine_female = PersonalityEngine(PersonalityConfig(speaker_id="DaNang-Nu-1-BL"))
        self.engine_male = PersonalityEngine(PersonalityConfig(speaker_id="DaNang-Nam-1-BL"))

    def test_persona_names(self):
        self.assertEqual(self.engine_female.persona_name, "Linh")
        self.assertEqual(self.engine_female.full_persona_name, "Linh AI")
        self.assertEqual(self.engine_male.persona_name, "Nam")
        self.assertEqual(self.engine_male.full_persona_name, "Nam AI")

    def test_humor_gating_emergency_situation(self):
        """Emergency or safety issues must disable humor completely and use serious tone."""
        queries = [
            "Bạn ơi mình bị mất hộ chiếu và ví tiền rồi, có công an gần đây không?",
            "Có bệnh viện cấp cứu nào gần cầu Rồng không?",
        ]
        for q in queries:
            tone, humor_allowed, hint = self.engine_female.evaluate_context(q)
            self.assertEqual(tone, CompanionTone.CLEAR_SERIOUS)
            self.assertFalse(humor_allowed)

    def test_playful_banter_food_and_entertainment(self):
        """Food, coffee, night markets, and fun queries must trigger playful witty tone."""
        queries = [
            "Tối nay đói bụng quá, có quán bánh xèo nào ăn sập Đà Nẵng không?",
            "Chỉ mình quán cà phê view chill chill sống ảo với!",
            "Đi chơi vui vui ở đâu bây giờ bạn ơi?",
        ]
        for q in queries:
            tone, humor_allowed, hint = self.engine_female.evaluate_context(q)
            self.assertEqual(tone, CompanionTone.PLAYFUL_WITTY)
            self.assertTrue(humor_allowed)

    def test_empathy_support_tired_or_lazy(self):
        """When user is exhausted or wants to sleep in, agent must show empathy with chill banter."""
        tone, humor_allowed, hint = self.engine_female.evaluate_context("Mệt quá, hôm nay lười đi bộ quá bạn ơi")
        self.assertEqual(tone, CompanionTone.GENTLE_EMPATHETIC)
        self.assertTrue(humor_allowed)
        self.assertEqual(hint, "empathy_chill")

    def test_quick_pause_response(self):
        """When user asks to wait or be quiet, engine acknowledges playfully and respects silence."""
        queries = ["Chờ tí nhé", "Đợi một chút", "Khoan đã bạn ơi", "Im lặng nào"]
        for q in queries:
            tone, humor_allowed, hint = self.engine_female.evaluate_context(q)
            self.assertEqual(hint, "pause_acknowledged")

        pause_resp = self.engine_female.get_quick_pause_response()
        self.assertIsInstance(pause_resp, str)
        self.assertGreater(len(pause_resp), 10)
        self.assertTrue(any(w in pause_resp.lower() for w in ["khóa môi", "im lặng", "đợi bạn"]))

    def test_sanitize_robotic_speech(self):
        """Engine must remove robotic customer service formulas."""
        robotic_samples = [
            ("Tôi có thể giúp gì cho bạn hôm nay? Đà Nẵng có Cầu Rồng rất đẹp.", "Đà Nẵng có Cầu Rồng rất đẹp."),
            ("Dưới đây là danh sách các món ngon: Mì Quảng, bánh xèo.", "các món ngon: Mì Quảng, bánh xèo."),
            ("Chào bạn! Hôm nay trời nắng ráo rất thích hợp tắm biển.", "Hôm nay trời nắng ráo rất thích hợp tắm biển."),
        ]
        for raw, expected in robotic_samples:
            cleaned = self.engine_female.sanitize_companion_speech(raw)
            self.assertEqual(cleaned, expected)


if __name__ == "__main__":
    unittest.main()
