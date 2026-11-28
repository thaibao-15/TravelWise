import unittest
import time
from proactive import ProactiveDialogueManager, AdaptiveSilenceManager


class TestProactiveDialogueManager(unittest.TestCase):
    def setUp(self):
        self.mgr = ProactiveDialogueManager(persona_name="Linh")

    def test_topic_inference_food(self):
        self.mgr.update_topic_from_text("Cho mình hỏi ở Đà Nẵng có quán bánh xèo và hải sản nào ngon không?")
        self.assertEqual(self.mgr.last_topic, "food")
        follow_up = self.mgr.generate_follow_up()
        self.assertTrue(len(follow_up) > 10)
        self.assertIsInstance(follow_up, str)

    def test_topic_inference_attractions(self):
        self.mgr.update_topic_from_text("Bán đảo Sơn Trà và Cầu Rồng có gì chơi?")
        self.assertEqual(self.mgr.last_topic, "attractions")
        follow_up = self.mgr.generate_follow_up()
        self.assertTrue(len(follow_up) > 10)

    def test_topic_inference_planning(self):
        self.mgr.update_topic_from_text("Lên giúp mình lịch trình tour 3 ngày 2 đêm nhé")
        self.assertEqual(self.mgr.last_topic, "planning")
        follow_up = self.mgr.generate_follow_up()
        self.assertTrue(len(follow_up) > 10)

    def test_topic_inference_stay(self):
        self.mgr.update_topic_from_text("Khách sạn hoặc resort nào view biển đẹp?")
        self.assertEqual(self.mgr.last_topic, "stay")
        follow_up = self.mgr.generate_follow_up()
        self.assertTrue(len(follow_up) > 10)

    def test_non_repetitive_prompts(self):
        self.mgr.update_topic_from_text("tìm quán ăn ngon")
        prompts = [self.mgr.generate_follow_up() for _ in range(3)]
        # All 3 generated follow-ups within the pool should be distinct before recycling
        self.assertEqual(len(set(prompts)), 3)


class TestAdaptiveSilenceManager(unittest.TestCase):
    def setUp(self):
        self.silence_mgr = AdaptiveSilenceManager(
            silence_threshold_seconds=10.0,
            cooldown_seconds=30.0,
            max_consecutive_nudges=2,
        )

    def test_no_trigger_before_threshold(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts
        # Only 5 seconds elapsed
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=start_ts + 5.0))

    def test_trigger_after_threshold(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts
        # 11 seconds elapsed -> should trigger
        self.assertTrue(self.silence_mgr.should_trigger_nudge(current_ts=start_ts + 11.0))

    def test_cooldown_enforcement(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts

        # 1st trigger at 1011.0s
        trigger_ts = start_ts + 11.0
        self.assertTrue(self.silence_mgr.should_trigger_nudge(current_ts=trigger_ts))
        self.silence_mgr.record_nudge_triggered(current_ts=trigger_ts)
        self.assertEqual(self.silence_mgr.consecutive_nudges, 1)

        # 15s after trigger (ts=1026.0s): Cooldown is 30s, so it must NOT trigger
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=trigger_ts + 15.0))

        # 31s after trigger (ts=1042.0s): Cooldown expired and silence >= 10s -> triggers 2nd nudge
        self.assertTrue(self.silence_mgr.should_trigger_nudge(current_ts=trigger_ts + 31.0))
        self.silence_mgr.record_nudge_triggered(current_ts=trigger_ts + 31.0)
        self.assertEqual(self.silence_mgr.consecutive_nudges, 2)

        # After max_consecutive_nudges (2), even after cooldown expires, it must STOP bugging user
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=trigger_ts + 70.0))

    def test_user_speech_resets_nudges(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts
        self.silence_mgr.record_nudge_triggered(current_ts=start_ts + 11.0)
        self.assertEqual(self.silence_mgr.consecutive_nudges, 1)

        # User speaks
        self.silence_mgr.on_user_speech_detected()
        self.assertEqual(self.silence_mgr.consecutive_nudges, 0)
        self.assertFalse(self.silence_mgr.is_paused)

    def test_agent_active_blocks_nudge(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts
        self.silence_mgr.on_agent_speech_started()
        self.assertTrue(self.silence_mgr.is_agent_active)
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=start_ts + 20.0))

        # Agent finishes
        self.silence_mgr.on_agent_speech_completed()
        self.assertFalse(self.silence_mgr.is_agent_active)

    def test_paused_mode_blocks_nudge(self):
        start_ts = 1000.0
        self.silence_mgr.last_activity_ts = start_ts
        self.silence_mgr.set_paused(True)
        self.assertTrue(self.silence_mgr.is_paused)
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=start_ts + 25.0))

        # Resumed
        self.silence_mgr.set_paused(False)
        self.assertFalse(self.silence_mgr.is_paused)
        self.assertTrue(self.silence_mgr.should_trigger_nudge(current_ts=start_ts + 25.0))


if __name__ == "__main__":
    unittest.main()
