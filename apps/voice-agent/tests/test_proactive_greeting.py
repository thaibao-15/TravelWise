"""Unit tests for Phase 1: Proactive Dynamic Greeting and Session Warmup."""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from agent import clean_for_tts, generate_proactive_greeting
from coordinator import ConversationCoordinator


class TestProactiveGreeting(unittest.TestCase):
    """Test suite for dynamic, context-aware greeting generation and duplicate guards."""

    def test_morning_greeting_female_persona(self):
        """At 8:00 AM with female speaker, greeting must include Linh and morning vibe."""
        greeting = generate_proactive_greeting(speaker_id="DaNang-Nu-1-BL", hour=8)
        self.assertIsInstance(greeting, str)
        self.assertGreater(len(greeting), 15)
        self.assertTrue("Linh" in greeting)
        self.assertTrue(any(w in greeting.lower() for w in ["sáng", "cà phê", "ngày mới"]))

    def test_afternoon_greeting_male_persona(self):
        """At 14:00 with male speaker, greeting must include Nam and afternoon/lunch vibe."""
        greeting = generate_proactive_greeting(speaker_id="DaNang-Nam-1-BL", hour=14)
        self.assertIsInstance(greeting, str)
        self.assertGreater(len(greeting), 15)
        self.assertTrue("Nam" in greeting)
        self.assertTrue(any(w in greeting.lower() for w in ["trưa", "alo", "vi vu", "chiều"]))

    def test_evening_greeting(self):
        """At 20:00, greeting must have relaxed evening/chill vibe."""
        greeting = generate_proactive_greeting(speaker_id="DaNang-Nu-1-BL", hour=20)
        self.assertTrue("Linh" in greeting)
        self.assertTrue(any(w in greeting.lower() for w in ["tối", "chill", "dạo", "ăn vặt"]))

    def test_late_night_greeting(self):
        """At 1:00 AM, greeting must have warm, playful late-night vibe."""
        greeting = generate_proactive_greeting(speaker_id="DaNang-Nam-1-BL", hour=1)
        self.assertTrue("Nam" in greeting)
        self.assertTrue(any(w in greeting.lower() for w in ["cú đêm", "chưa ngủ", "khuya", "thức"]))

    def test_greeting_is_clean_for_tts(self):
        """Greeting text must not contain markdown asterisks, hashes or brackets."""
        for hour in [7, 12, 19, 2]:
            greeting = generate_proactive_greeting(speaker_id="DaNang-Nu-1-BL", hour=hour)
            cleaned = clean_for_tts(greeting)
            self.assertEqual(greeting, cleaned)
            self.assertNotIn("*", cleaned)
            self.assertNotIn("#", cleaned)
            self.assertNotIn("[", cleaned)

    def test_greeting_duplicate_guard(self):
        """Simulate proactive greeting duplicate guard logic."""
        coordinator = ConversationCoordinator(conversation_id=101)
        _greeting_played = False
        greeting_calls = []

        async def simulate_welcome_voice():
            nonlocal _greeting_played
            if _greeting_played:
                return
            _greeting_played = True

            text = generate_proactive_greeting("DaNang-Nu-1-BL", hour=9)
            turn_id = coordinator.start_new_turn(text)
            greeting_calls.append((turn_id, text))
            coordinator.record_tts_complete(turn_id, text)

        async def run_test():
            # Call concurrently twice
            await asyncio.gather(simulate_welcome_voice(), simulate_welcome_voice())

        asyncio.run(run_test())

        # Assert exactly one greeting was generated and recorded
        self.assertEqual(len(greeting_calls), 1)
        self.assertEqual(coordinator.current_turn_id, 1)
        self.assertFalse(coordinator.is_busy)


if __name__ == "__main__":
    unittest.main()
