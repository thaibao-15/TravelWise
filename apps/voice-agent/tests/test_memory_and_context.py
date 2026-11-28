import unittest
from memory import SessionMemoryManager, UserEntityMemory
from proactive import ProactiveDialogueManager


class TestSessionMemoryManager(unittest.TestCase):
    def setUp(self):
        self.mem = SessionMemoryManager(max_turns=5)

    def test_entity_extraction_destination_and_days(self):
        self.mem.add_user_turn(1, "Mình muốn đi du lịch Đà Nẵng 3 ngày 2 đêm.")
        self.assertIn("Đà Nẵng", self.mem.entities.destinations)
        self.assertEqual(self.mem.entities.duration_days, 3)
        self.assertEqual(self.mem.active_topic, "planning")

    def test_entity_extraction_party_and_food(self):
        self.mem.add_user_turn(1, "Chuyến này mình đi cùng người yêu, muốn ăn hải sản và mì quảng.")
        self.assertIsNotNone(self.mem.entities.travel_party)
        self.assertIn("người yêu", self.mem.entities.travel_party or "")
        self.assertIn("hải sản", self.mem.entities.food_preferences)
        self.assertIn("mì quảng", self.mem.entities.food_preferences)
        self.assertEqual(self.mem.active_topic, "food")

    def test_entity_extraction_hotel(self):
        self.mem.add_user_turn(1, "Tìm giúp mình khách sạn gần biển giá tiết kiệm nhé.")
        self.assertEqual(self.mem.entities.hotel_preference, "sát biển")
        self.assertEqual(self.mem.entities.budget_preference, "tiết kiệm")
        self.assertEqual(self.mem.active_topic, "stay")

    def test_sliding_window_max_turns(self):
        for i in range(8):
            self.mem.add_user_turn(i, f"Câu hỏi số {i}")
        self.assertEqual(len(self.mem.recent_turns), 5)
        self.assertEqual(self.mem.recent_turns[-1].text, "Câu hỏi số 7")

    def test_contextual_query_pronoun_stitching(self):
        self.mem.add_user_turn(1, "Bà Nà Hills có đẹp không bạn?")
        self.assertEqual(self.mem.get_recent_entity(), "Bà Nà Hills")

        # Dependent query with pronoun 'ở đó'
        stitched = self.mem.resolve_contextual_query("ở đó có gì vui?")
        self.assertIn("Bà Nà Hills", stitched)
        self.assertIn("ở đó có gì vui?", stitched)

        # Dependent query with 'giá vé bao nhiêu'
        stitched_ticket = self.mem.resolve_contextual_query("giá vé bao nhiêu?")
        self.assertIn("Bà Nà Hills", stitched_ticket)

        # Standalone query should not be changed
        standalone = "Thời tiết Hội An ngày mai thế nào?"
        self.assertEqual(self.mem.resolve_contextual_query(standalone), standalone)

    def test_avoid_asking_repeated_questions(self):
        # 1. Before slot is known
        self.assertFalse(self.mem.has_asked_about("duration"))
        self.assertFalse(self.mem.has_asked_about("party"))

        # 2. User fills the duration slot
        self.mem.add_user_turn(1, "Mình dự định đi 4 ngày.")
        self.assertTrue(self.mem.has_asked_about("duration"))

        # 3. Assistant asks about travel party in turn 2
        self.mem.add_assistant_turn(2, "Bạn đi cùng người yêu hay bạn bè thế nè?")
        self.assertTrue(self.mem.has_asked_about("party"))

    def test_context_summary(self):
        self.mem.add_user_turn(1, "Lên lịch trình Đà Nẵng 3 ngày cùng người yêu, thích ăn hải sản.")
        summary = self.mem.entities.to_summary_string()
        self.assertIn("Đà Nẵng", summary)
        self.assertIn("3 ngày", summary)
        self.assertIn("người yêu", summary)
        self.assertIn("hải sản", summary)


class TestProactiveDialogueWithMemory(unittest.TestCase):
    def setUp(self):
        self.mem = SessionMemoryManager()
        self.proactive = ProactiveDialogueManager(persona_name="Linh", memory_manager=self.mem)

    def test_proactive_follow_up_adapts_to_known_duration(self):
        # User shares destination and duration
        self.mem.add_user_turn(1, "Lên lịch trình đi Đà Nẵng 4 ngày cùng người yêu.")
        self.proactive.last_topic = "planning"

        follow_up = self.proactive.generate_follow_up()
        # Should NEVER ask redundant questions for already-known slots
        self.assertNotIn("bạn dự định dành ra mấy ngày", follow_up.lower())
        self.assertNotIn("đi cùng người yêu, bạn bè hay đi chill một mình thế", follow_up.lower())
        # Both candidate options in planning pool are now tailored to user info
        self.assertTrue("4 ngày" in follow_up or "người yêu" in follow_up)

    def test_proactive_follow_up_adapts_to_known_destination(self):
        self.mem.add_user_turn(1, "Mình đang ở Đà Nẵng.")
        self.proactive.last_topic = "food"

        follow_up = self.proactive.generate_follow_up()
        # Follow-up should mention 'ở Đà Nẵng'
        self.assertIn("ở Đà Nẵng", follow_up)


if __name__ == "__main__":
    unittest.main()
