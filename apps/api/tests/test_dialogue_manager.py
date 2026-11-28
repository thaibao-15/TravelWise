"""
Unit & Scenario Tests for Proactive Dialogue Manager, Personality Engine,
Humor Strategy, Incremental Context Memory, and Emotion Inference (Phase 7).
"""

import unittest
from langchain_core.messages import AIMessage, HumanMessage

from app.services.dialogue_manager import (
    ConversationMode,
    ConversationStage,
    DialogueManager,
    EmotionType,
)


class TestDialogueManagerAndPersonality(unittest.TestCase):
    """Verifies Conversation Testing requirements (Section 13)."""

    def test_proactive_greeting_and_casual_conversation(self):
        """AI proactively starts conversation with warm greeting & playful curiosity."""
        state = DialogueManager.analyze_turn(
            user_message="Xin chào Linh AI",
            chat_history=[],
        )
        self.assertEqual(state.conversation_mode, ConversationMode.CASUAL_CONVERSATION.value)
        self.assertEqual(state.current_stage, ConversationStage.GREETING_WARMUP.value)
        self.assertEqual(state.emotion, EmotionType.HAPPY.value)
        self.assertTrue(state.humor_allowed)
        self.assertEqual(state.next_action, "proactive_warm_greeting")

    def test_destination_announcement_triggers_excited_humor_and_style_question(self):
        """When user says 'Tôi muốn đi Đà Nẵng', AI enters trip_planning with excited emotion and asks travel style."""
        state = DialogueManager.analyze_turn(
            user_message="Tôi muốn đi Đà Nẵng",
            chat_history=[],
        )
        self.assertEqual(state.conversation_mode, ConversationMode.TRIP_PLANNING.value)
        self.assertEqual(state.collected_information["destination"], "Đà Nẵng")
        self.assertNotIn("destination", state.missing_information)
        self.assertEqual(state.emotion, EmotionType.EXCITED.value)
        self.assertTrue(state.humor_allowed)
        self.assertEqual(state.next_action, "ask_travel_style_with_humor")

    def test_multi_turn_context_memory_never_repeats_known_questions(self):
        """AI remembers destination, duration, and interests across turns and asks the next missing slot."""
        history = [
            HumanMessage(content="Tôi muốn đi Đà Nẵng 3 ngày"),
            AIMessage(content="Tuyệt vời! Bạn thích khám phá cảnh đẹp hay ẩm thực?"),
        ]
        state = DialogueManager.analyze_turn(
            user_message="Mình thích tắm biển Mỹ Khê và ăn hải sản",
            chat_history=history,
        )
        self.assertEqual(state.collected_information["destination"], "Đà Nẵng")
        self.assertEqual(state.collected_information["duration"], 3)
        self.assertIn("beach", state.collected_information["interests"])
        self.assertIn("food", state.collected_information["interests"])
        # Must NOT re-ask destination, duration, or interests!
        self.assertNotIn("destination", state.missing_information)
        self.assertNotIn("duration", state.missing_information)
        self.assertNotIn("interests", state.missing_information)
        # Next logical priority question is companions
        self.assertEqual(state.next_action, "ask_companions")

    def test_topic_switch_to_food_discovery_and_playful_emotion(self):
        """AI smoothly switches mode when user changes topic to local food."""
        history = [
            HumanMessage(content="Tôi định đi Đà Nẵng 2 ngày"),
        ]
        state = DialogueManager.analyze_turn(
            user_message="Ở đó tối nay ăn món gì ngon nhỉ?",
            chat_history=history,
        )
        self.assertEqual(state.conversation_mode, ConversationMode.FOOD_DISCOVERY.value)
        self.assertEqual(state.emotion, EmotionType.PLAYFUL.value)
        self.assertEqual(state.next_action, "recommend_food_and_ask_taste")
        # Still retains destination memory from previous turn
        self.assertEqual(state.collected_information["destination"], "Đà Nẵng")

    def test_empathy_mode_disables_forced_humor_when_user_is_tired_or_raining(self):
        """AI switches to empathetic mode and disables jokes when user reports fatigue or bad weather."""
        state = DialogueManager.analyze_turn(
            user_message="Hôm nay trời mưa to mà mình cũng hơi mệt, ngại đi xa quá",
            chat_history=[],
        )
        self.assertEqual(state.conversation_mode, ConversationMode.TRAVEL_COMPANION.value)
        self.assertEqual(state.emotion, EmotionType.EMPATHETIC.value)
        self.assertFalse(state.humor_allowed)
        self.assertEqual(state.next_action, "empathize_and_adapt_plan")

    def test_storytelling_emotion_for_cultural_and_legend_queries(self):
        """AI switches to storytelling mode when asked about legends or cultural history."""
        state = DialogueManager.analyze_turn(
            user_message="Kể cho mình nghe truyền thuyết và lịch sử Chùa Linh Ứng Sơn Trà đi",
            chat_history=[],
        )
        self.assertEqual(state.conversation_mode, ConversationMode.DISCOVERY.value)
        self.assertEqual(state.emotion, EmotionType.STORYTELLING.value)
        self.assertFalse(state.humor_allowed)

    def test_adaptive_persona_for_male_and_female_voice(self):
        """Persona name adapts to Nam AI for male voice and Linh AI for female voice."""
        state_female = DialogueManager.analyze_turn(
            user_message="Xin chào",
            speaker_id="DaNang-Nu-1-BL",
        )
        state_male = DialogueManager.analyze_turn(
            user_message="Xin chào",
            speaker_id="HaNoi-Nam-1-BL",
        )
        self.assertEqual(state_female.persona_name, "Linh")
        self.assertEqual(state_male.persona_name, "Nam")
        directive_male = DialogueManager.build_dynamic_directive(state_male, is_voice=True)
        self.assertIn("NAM AI", directive_male)


if __name__ == "__main__":
    unittest.main()
