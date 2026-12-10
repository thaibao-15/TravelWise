"""Comprehensive test suite for TravelWise AI Emotional Companion (12 required scenarios).

Tests:
1. Happy conversation.
2. Sad user.
3. Playful conversation.
4. Curious conversation.
5. Silence detection & Proactive state machine.
6. Proactive greeting.
7. User interruption & stale turn rejection.
8. Mute / pause behavior.
9. Audio/avatar synchronization (standardized v1 emotion_event protocol & network deduplication).
10. Session reconnection.
11. Flutter Web & Android protocol compatibility.
12. Safety / emergency concern override (CONCERNED + CALM, never playful).
"""

import asyncio
import json
import unittest

from agent import generate_proactive_greeting
from coordinator import ConversationCoordinator
from emotion import (
    EmotionAnalyzer,
    EmotionEvent,
    EmotionManager,
    EmotionPublisher,
    EmotionSelector,
    EmotionState,
)
from memory import SessionMemoryManager
from personality import CompanionTone, PersonalityConfig, PersonalityEngine
from proactive import (
    AdaptiveSilenceManager,
    ProactiveBehaviorType,
    ProactiveDialogueManager,
    ProactiveState,
)


class TestTravelWiseEmotionalCompanion(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.emotion_mgr = EmotionManager()
        self.memory = SessionMemoryManager()
        self.personality = PersonalityEngine(PersonalityConfig(speaker_id="DaNang-Nu-1-BL"))
        self.proactive = ProactiveDialogueManager(persona_name="Linh", memory_manager=self.memory)
        self.silence_mgr = AdaptiveSilenceManager(
            silence_threshold_seconds=10.0,
            cooldown_seconds=30.0,
            max_consecutive_nudges=2,
        )

    def test_01_happy_conversation(self) -> None:
        """1. Happy conversation produces warm HAPPY/EXCITED emotion state."""
        ev = self.emotion_mgr.process_turn(
            turn_id=1,
            user_text="Cảm ơn Linh nhiều nha, chuyến đi hôm nay vui lắm!",
            raw_llm_emotion="happy",
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertIn(ev.primary, (EmotionState.HAPPY, EmotionState.PLAYFUL, EmotionState.EXCITED))
        self.assertGreaterEqual(ev.intensity, 0.7)
        self.assertEqual(ev.turn_id, "turn_001")

    def test_02_sad_user_triggers_sad_empathetic_emotion(self) -> None:
        """2. Sad user triggers SAD primary emotion with EMPATHETIC secondary and soft voice style."""
        ev = self.emotion_mgr.process_turn(
            turn_id=2,
            user_text="Hôm nay mình đang buồn quá, chuyến đi bị hủy mất rồi, cô đơn ghê.",
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.primary, EmotionState.SAD)
        self.assertEqual(ev.secondary, EmotionState.EMPATHETIC)
        self.assertEqual(ev.voice.style, "compassionate_soft")
        self.assertEqual(ev.avatar.expression, "soft_sympathy")

    def test_03_playful_conversation_and_banter(self) -> None:
        """3. Playful conversation triggers PLAYFUL primary emotion with head_tilt gesture."""
        ev = self.emotion_mgr.process_turn(
            turn_id=3,
            user_text="Tối nay đi ăn sập chợ đêm Sơn Trà và sống ảo cháy phố cùng mình nha!",
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.primary, EmotionState.PLAYFUL)
        self.assertEqual(ev.secondary, EmotionState.HAPPY)
        self.assertEqual(ev.voice.style, "playful")
        self.assertEqual(ev.avatar.gesture, "head_tilt")

    def test_04_curious_inquiry_conversation(self) -> None:
        """4. Curious travel question triggers CURIOUS primary emotion."""
        ev = self.emotion_mgr.process_turn(
            turn_id=4,
            user_text="Tại sao Cầu Rồng lại phun lửa vào cuối tuần và ở đâu xem đẹp nhất?",
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.primary, EmotionState.CURIOUS)
        self.assertEqual(ev.secondary, EmotionState.PLAYFUL)
        self.assertEqual(ev.avatar.expression, "inquisitive")

    def test_05_adaptive_silence_detection_and_proactive_state_machine(self) -> None:
        """5. Silence detection transitions explicitly through ProactiveState states."""
        self.silence_mgr.last_activity_ts = 100.0
        self.silence_mgr.last_proactive_ts = 0.0

        self.assertEqual(self.silence_mgr.state, ProactiveState.MONITORING_SILENCE)
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=105.0))
        self.assertTrue(self.silence_mgr.should_trigger_nudge(current_ts=111.0))

        self.memory.add_user_turn(1, "Mình đang ở Đà Nẵng muốn tìm món ăn ngon")
        self.proactive.update_topic_from_text("Mình đang ở Đà Nẵng muốn tìm món ăn ngon")
        behavior, msg, emotion = self.proactive.select_proactive_behavior()
        self.assertEqual(behavior, ProactiveBehaviorType.PLAYFUL_INTERACTION)
        self.assertEqual(emotion, "playful")
        self.assertTrue(len(msg) > 10)

        self.silence_mgr.record_nudge_triggered(current_ts=111.0)
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=125.0))

    def test_06_proactive_greeting_and_emotion(self) -> None:
        """6. Proactive greeting generates natural Vietnamese greeting and EXCITED emotion."""
        greeting = generate_proactive_greeting("DaNang-Nu-1-BL", hour=9)
        self.assertIn("Linh", greeting)
        ev = self.emotion_mgr.set_explicit_emotion(
            turn_id=1,
            primary=EmotionState.EXCITED,
            secondary=EmotionState.HAPPY,
            intensity=0.88,
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.primary, EmotionState.EXCITED)

    def test_07_user_interruption_resets_emotion_and_blocks_stale_turns(self) -> None:
        """7. User interruption resets emotion to NEUTRAL and prevents stale turn overrides."""
        self.emotion_mgr.process_turn(turn_id=5, user_text="Tạo lịch trình Đà Nẵng tuyệt vời!")
        self.assertEqual(self.emotion_mgr.latest_numeric_turn_id, 5)

        # Stale turn 3 arrives late -> must be rejected (returns None)
        stale_ev = self.emotion_mgr.process_turn(turn_id=3, user_text="Buồn quá")
        self.assertIsNone(stale_ev)
        self.assertNotEqual(self.emotion_mgr.current_emotion, EmotionState.SAD)

        # User interrupts during turn 5 -> immediately resets to NEUTRAL
        reset_ev = self.emotion_mgr.on_interruption(turn_id=5)
        self.assertEqual(reset_ev.primary, EmotionState.NEUTRAL)
        self.assertEqual(self.emotion_mgr.current_emotion, EmotionState.NEUTRAL)

    def test_08_mute_and_pause_respects_silence_state_machine(self) -> None:
        """8. Mute / pause puts Proactive Engine into PAUSED_MUTE and blocks proactive triggers."""
        self.silence_mgr.set_paused(True)
        self.assertEqual(self.silence_mgr.state, ProactiveState.PAUSED_MUTE)
        self.assertFalse(self.silence_mgr.should_trigger_nudge(current_ts=9999.0))

        # Speaking again automatically unpauses
        self.silence_mgr.on_user_speech_detected()
        self.assertEqual(self.silence_mgr.state, ProactiveState.MONITORING_SILENCE)

    async def test_09_audio_avatar_synchronization_v1_protocol_and_deduplication(self) -> None:
        """9. Standardized v1 emotion_event protocol matches spec and suppresses duplicate network sends."""
        sent_packets = []

        async def mock_send(room, payload):
            sent_packets.append(payload)

        publisher = EmotionPublisher(mock_send)
        ev = self.emotion_mgr.set_explicit_emotion(
            turn_id="turn_001",
            primary=EmotionState.PLAYFUL,
            secondary=EmotionState.HAPPY,
            intensity=0.8,
        )
        published_first = await publisher.publish(room="mock_room", event=ev)
        self.assertTrue(published_first)
        self.assertEqual(len(sent_packets), 2)  # 1 emotion_event v1 + 1 legacy emotion packet

        v1_pkt = sent_packets[0]
        self.assertEqual(v1_pkt["type"], "emotion_event")
        self.assertEqual(v1_pkt["version"], 1)
        self.assertEqual(v1_pkt["turn_id"], "turn_001")
        self.assertEqual(v1_pkt["emotion"]["primary"], "playful")
        self.assertEqual(v1_pkt["emotion"]["secondary"], "happy")
        self.assertEqual(v1_pkt["emotion"]["intensity"], 0.8)
        self.assertEqual(v1_pkt["voice"]["style"], "playful")
        self.assertEqual(v1_pkt["avatar"]["expression"], "smile")
        self.assertEqual(v1_pkt["avatar"]["gesture"], "head_tilt")

        # Duplicate publish for identical turn & emotion must be suppressed
        published_dup = await publisher.publish(room="mock_room", event=ev)
        self.assertFalse(published_dup)
        self.assertEqual(len(sent_packets), 2)

    def test_10_session_reconnection_and_track_resubscription(self) -> None:
        """10. Session coordinator and emotion manager preserve state across track reconnection."""
        coord = ConversationCoordinator(conversation_id=101, user_id=7)
        t1 = coord.start_new_turn("Câu hỏi trước khi rớt mạng")
        coord.handle_interruption("Network reconnect")
        self.assertFalse(coord.is_busy)

        t2 = coord.start_new_turn("Câu hỏi sau khi kết nối lại")
        self.assertGreater(t2, t1)
        ev = self.emotion_mgr.process_turn(turn_id=t2, user_text="Kết nối lại rồi vui quá!")
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.numeric_turn_id, t2)

    def test_11_flutter_web_and_android_protocol_compatibility(self) -> None:
        """11. All 10 EmotionState payloads serialize cleanly to UTF-8 JSON for Flutter Web & Android."""
        for state in EmotionState:
            ev = self.emotion_mgr.set_explicit_emotion(
                turn_id=10,
                primary=state,
                secondary=EmotionState.CALM,
                intensity=0.75,
            )
            assert ev is not None
            encoded = json.dumps(ev.to_payload(), ensure_ascii=False).encode("utf-8")
            decoded = json.loads(encoded.decode("utf-8"))
            self.assertEqual(decoded["type"], "emotion_event")
            self.assertEqual(decoded["emotion"]["primary"], state.value)
            self.assertIn("expression", decoded["avatar"])
            self.assertIn("gesture", decoded["avatar"])
            self.assertIn("duration_ms", decoded["avatar"])

    def test_12_safety_concern_override_never_jokes(self) -> None:
        """12. Emergency or safety issue triggers CONCERNED + CALM and disables playful humor."""
        ev = self.emotion_mgr.process_turn(
            turn_id=12,
            user_text="Mình bị mất ví và hộ chiếu ở chợ đêm rồi, phải báo công an ở đâu?",
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.primary, EmotionState.CONCERNED)
        self.assertEqual(ev.secondary, EmotionState.CALM)
        self.assertEqual(ev.voice.style, "clear_serious")

    def test_13_emotion_aware_speech_shaper_and_prosodic_tts_speed(self) -> None:
        """13. PersonalityEngine shapes emotional speech, strips repeated openers, and adjusts TTS prosodic pace."""
        # Deduplicates repeated 'Ủa,' opener when previous assistant turn already began with 'Ủa'
        prev_turns = ["Ủa, đi Đà Nẵng mà chưa ăn mì Quảng á?"]
        shaped = self.personality.shape_emotion_aware_speech(
            "Ủa, bạn cũng chưa ghé Cầu Vàng luôn hả?",
            emotion="playful",
            recent_assistant_texts=prev_turns,
        )
        self.assertEqual(shaped, "Bạn cũng chưa ghé Cầu Vàng luôn hả?")

        # Strips generic customer-service question when emotion is empathetic
        emp_shaped = self.personality.shape_emotion_aware_speech(
            "Nghe có vẻ hôm nay bạn không được vui lắm nhỉ. Không sao đâu, mình ở đây nghe bạn kể mà. Bạn có cần mình giúp gì thêm không?",
            emotion="empathetic",
        )
        self.assertNotIn("giúp gì thêm không", emp_shaped)

        # Prosodic speed adjustments
        self.assertGreater(
            float(self.personality.get_prosodic_tts_speed("1.0", "excited")),
            float(self.personality.get_prosodic_tts_speed("1.0", "empathetic")),
        )


if __name__ == "__main__":
    unittest.main()
