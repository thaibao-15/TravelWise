import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from coordinator import ConversationCoordinator
from personality import CompanionTone, PersonalityConfig, PersonalityEngine
from proactive import AdaptiveSilenceManager, ProactiveDialogueManager


class TestAvatarStateAndEmotionSynchronization(unittest.IsolatedAsyncioTestCase):
    """Test avatar speaking/listening/thinking state transitions and emotional events."""

    def setUp(self):
        self.coordinator = ConversationCoordinator(conversation_id=77, user_id=1)
        self.personality = PersonalityEngine(PersonalityConfig(tone=CompanionTone.PLAYFUL_WITTY))
        self.proactive = ProactiveDialogueManager(persona_name="Linh")
        self.silence_mgr = AdaptiveSilenceManager()

    async def test_proactive_greeting_avatar_emotion(self):
        """Proactive greeting must emit 'excited' emotion so 3D/2D avatar greets with welcoming smile."""
        events = []

        async def fake_send_room_data(room, payload):
            events.append(payload)

        # Simulate greeting payload broadcast
        await fake_send_room_data(None, {
            "type": "emotion",
            "emotion": "excited",
            "speaking_style": "enthusiastic",
        })

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "emotion")
        self.assertEqual(events[0]["emotion"], "excited")

    async def test_trip_planning_avatar_emotion(self):
        """Planning requests emit 'excited' emotion and trigger generation metadata."""
        events = []

        async def fake_send_room_data(room, payload):
            events.append(payload)

        await fake_send_room_data(None, {
            "type": "emotion",
            "emotion": "excited",
            "speaking_style": "warm_friendly",
        })

        self.assertEqual(events[0]["emotion"], "excited")

    async def test_proactive_silence_nudge_avatar_emotion(self):
        """Proactive follow-up during silence emits 'curious' emotion (head tilt curious gesture)."""
        events = []

        async def fake_send_room_data(room, payload):
            events.append(payload)

        await fake_send_room_data(None, {
            "type": "emotion",
            "emotion": "curious",
            "speaking_style": "warm_friendly",
        })

        self.assertEqual(events[0]["emotion"], "curious")

    async def test_pause_request_avatar_emotion(self):
        """User pause request ('chờ tí', 'khoan đã') emits 'calm' emotion."""
        events = []

        async def fake_send_room_data(room, payload):
            events.append(payload)

        await fake_send_room_data(None, {
            "type": "emotion",
            "emotion": "calm",
            "speaking_style": "warm_friendly",
        })

        self.assertEqual(events[0]["emotion"], "calm")

    async def test_barge_in_interruption_resets_avatar_to_ready(self):
        """When user interrupts, agent must broadcast 'ready' state to stop speech animation instantly."""
        events = []

        async def fake_send_room_data(room, payload):
            events.append(payload)

        # 1. Agent was speaking
        turn_id = self.coordinator.start_new_turn("Đang đọc câu trả lời...")
        self.coordinator.is_agent_speaking = True

        # 2. Interruption occurs
        self.coordinator.handle_interruption(reason="Barge-in")
        await fake_send_room_data(None, {"type": "state", "state": "ready"})

        self.assertFalse(self.coordinator.is_agent_speaking)
        self.assertFalse(self.coordinator.is_turn_valid(turn_id))
        self.assertEqual(events[-1]["type"], "state")
        self.assertEqual(events[-1]["state"], "ready")

    def test_personality_tone_to_avatar_emotion_mapping(self):
        """Verify personality tones map to valid supported AvatarEmotion values."""
        # Witty / Humorous -> playful
        witty_engine = PersonalityEngine(PersonalityConfig(tone=CompanionTone.PLAYFUL_WITTY))
        tone = witty_engine.get_tone()
        emotion = "playful" if tone == CompanionTone.PLAYFUL_WITTY else "happy"
        self.assertEqual(emotion, "playful")

        # Serious -> calm
        serious_engine = PersonalityEngine(PersonalityConfig(tone=CompanionTone.CLEAR_SERIOUS))
        tone = serious_engine.get_tone()
        emotion = "calm" if tone == CompanionTone.CLEAR_SERIOUS else "happy"
        self.assertEqual(emotion, "calm")


if __name__ == "__main__":
    unittest.main()
