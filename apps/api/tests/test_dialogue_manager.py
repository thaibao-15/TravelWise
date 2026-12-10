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

    def test_emotion_aware_nlg_playful_teasing_for_missed_local_food(self):
        """Playful teasing NLG triggers when user says they haven't tried a famous local dish."""
        state = DialogueManager.analyze_turn(
            user_message="Mình đi Đà Nẵng mấy lần rồi mà chưa ăn mì Quảng bao giờ",
            chat_history=[],
        )
        self.assertEqual(state.emotion, EmotionType.PLAYFUL.value)
        self.assertEqual(state.user_emotional_state, "playful")
        self.assertIn("PLAYFUL", state.nlg_guidance)
        directive = DialogueManager.build_dynamic_directive(state, is_voice=True)
        self.assertIn("Emotion-Aware NLG", directive)

    def test_emotion_aware_nlg_surprised_and_calm_and_anti_repetition(self):
        """Surprised and Calm emotions generate distinct NLG directives and prevent repeating recent openers."""
        state_surprised = DialogueManager.analyze_turn(
            user_message="Thật luôn á? Mình không ngờ Đà Nẵng có bãi đá đẹp vậy!",
            chat_history=[],
        )
        self.assertEqual(state_surprised.emotion, EmotionType.SURPRISED.value)
        self.assertIn("SURPRISED", state_surprised.nlg_guidance)

        history_with_opener = [
            HumanMessage(content="Đà Nẵng có gì vui?"),
            AIMessage(content="Ủa, đi Đà Nẵng mà chưa ăn mì Quảng á? Mình hơi thất vọng về bạn rồi nha!"),
        ]
        state_calm = DialogueManager.analyze_turn(
            user_message="Nhiều thứ quá mình hơi bối rối, cứ từ từ thong thả sắp xếp giúp mình nhé",
            chat_history=history_with_opener,
        )
        self.assertEqual(state_calm.emotion, EmotionType.CALM.value)
        self.assertIn("CALM", state_calm.nlg_guidance)
        # Anti-repetition rule must forbid repeating 'ủa' from the previous AI turn
        self.assertIn("'ủa'", state_calm.nlg_guidance)


if __name__ == "__main__":
    unittest.main()
