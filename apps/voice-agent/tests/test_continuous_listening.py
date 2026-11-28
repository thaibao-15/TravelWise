"""Unit tests for Phase 2: Continuous Listening across multiple conversational turns."""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from coordinator import ConversationCoordinator


class TestContinuousListening(unittest.TestCase):
    """Test suite ensuring audio pipeline and turn transitions remain continuously active."""

    def test_coordinator_busy_reset_on_turn_complete(self):
        """Coordinator must reset is_agent_thinking and is_agent_speaking after tts completion."""
        coordinator = ConversationCoordinator(conversation_id=200)
        turn_id = coordinator.start_new_turn("Hello")
        self.assertTrue(coordinator.is_agent_thinking)
        self.assertTrue(coordinator.is_busy)

        coordinator.record_tts_first_audio(turn_id)
        self.assertFalse(coordinator.is_agent_thinking)
        self.assertTrue(coordinator.is_agent_speaking)
        self.assertTrue(coordinator.is_busy)

        coordinator.record_tts_complete(turn_id, "Hello, nice to meet you!")
        self.assertFalse(coordinator.is_agent_thinking)
        self.assertFalse(coordinator.is_agent_speaking)
        self.assertFalse(coordinator.is_busy)

    def test_multi_turn_continuous_listening_sequence(self):
        """Simulate sequential turns without manual restarts or false duplicate rejections."""
        coordinator = ConversationCoordinator(conversation_id=201)
        active_turn_text = ""
        triggered_turns = []

        def _clear_active_turn():
            nonlocal active_turn_text
            active_turn_text = ""

        async def simulate_turn(text: str):
            nonlocal active_turn_text
            # Simulating trigger_turn logic
            clean = text.strip().lower()
            if clean == active_turn_text.strip().lower() and coordinator.is_busy:
                return False

            active_turn_text = text
            turn_id = coordinator.start_new_turn(text)
            triggered_turns.append(turn_id)

            # Simulate agent thinking & speaking
            await asyncio.sleep(0.01)
            coordinator.record_tts_first_audio(turn_id)
            await asyncio.sleep(0.01)
            coordinator.record_tts_complete(turn_id, f"Answer for {text}")
            _clear_active_turn()
            return True

        async def run_sequence():
            # Turn 1: user asks question
            res1 = await simulate_turn("Đà Nẵng có gì vui?")
            self.assertTrue(res1)
            self.assertEqual(coordinator.current_turn_id, 1)
            self.assertFalse(coordinator.is_busy)

            # Turn 2: user says short acknowledgment right after Turn 1 finishes
            res2 = await simulate_turn("Ừ, quán ăn nào ngon?")
            self.assertTrue(res2)
            self.assertEqual(coordinator.current_turn_id, 2)
            self.assertFalse(coordinator.is_busy)

            # Turn 3: user repeats question or confirms
            res3 = await simulate_turn("Ừ, quán ăn nào ngon?")
            self.assertTrue(res3)
            self.assertEqual(coordinator.current_turn_id, 3)
            self.assertFalse(coordinator.is_busy)

        asyncio.run(run_sequence())
        self.assertEqual(len(triggered_turns), 3)

    def test_interrupted_turn_recovers_to_ready_for_continuous_listening(self):
        """If turn 1 is interrupted, coordinator safely returns to listening state."""
        coordinator = ConversationCoordinator(conversation_id=202)
        turn_id = coordinator.start_new_turn("Long question...")
        coordinator.record_tts_first_audio(turn_id)
        self.assertTrue(coordinator.is_agent_speaking)

        # Barge-in happens
        coordinator.handle_interruption(reason="User barge-in")
        self.assertFalse(coordinator.is_turn_valid(turn_id))

        # Forced cleanup in agent's finally block
        coordinator.is_agent_thinking = False
        coordinator.is_agent_speaking = False
        self.assertFalse(coordinator.is_busy)

        # User speaks again immediately
        new_turn_id = coordinator.start_new_turn("Wait, tell me something else")
        self.assertGreater(new_turn_id, turn_id)
        self.assertTrue(coordinator.is_turn_valid(new_turn_id))
        self.assertFalse(coordinator._interruption_event.is_set())


if __name__ == "__main__":
    unittest.main()
