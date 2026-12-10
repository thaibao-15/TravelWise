"""Comprehensive test suite for TravelWise AI Play & Quiz System.

Covers all 14 required test scenarios:
1. AI proactively invites a quiz.
2. User accepts.
3. User rejects (and AI does not invite repeatedly).
4. User answers correctly by voice.
5. User answers incorrectly by voice (never mocked or humiliated).
6. User answers by text / UI data command.
7. User requests a hint.
8. User skips a question.
9. User ends the quiz.
10. AI explains the correct answer.
11. Avatar reacts to quiz results (emotion synchronization).
12. AI handles interruption during quiz speech.
13. User starts another quiz (streak & cumulative scoring).
14. Knowledge validation works correctly (including subjective funny/adventure challenges).
"""

import asyncio
import unittest

from coordinator import ConversationCoordinator
from memory import SessionMemoryManager
from proactive import ProactiveDialogueManager
from quiz import (
    AnswerEvaluator,
    QuizCategory,
    QuizDifficulty,
    QuizEventType,
    QuizKnowledgeValidator,
    QuizManager,
    QuizQuestion,
    QuizSessionState,
)


class TestTravelWiseQuizSystem(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.memory = SessionMemoryManager()
        self.quiz_mgr = QuizManager(
            persona_name="Linh",
            invitation_cooldown_seconds=60.0,
            max_unsolicited_invitations=2,
            default_quiz_length=3,
        )
        self.proactive_mgr = ProactiveDialogueManager(
            persona_name="Linh",
            memory_manager=self.memory,
            quiz_manager=self.quiz_mgr,
        )

    def test_01_ai_proactively_invites_quiz(self) -> None:
        """1. AI proactively invites a quiz when conditions are favorable."""
        self.memory.add_user_turn(1, "Mình đang tìm hiểu về ẩm thực Đà Nẵng.")
        self.proactive_mgr.update_topic_from_text("Mình đang tìm hiểu về ẩm thực Đà Nẵng.")

        out = self.proactive_mgr.maybe_generate_quiz_invitation(
            turn_id=2,
            is_paused=False,
            is_planning_active=False,
            is_serious_context=False,
            current_ts=100.0,
        )
        self.assertIsNotNone(out)
        assert out is not None
        self.assertTrue(out.handled)
        self.assertEqual(out.emotion, "playful")
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.WAITING_FOR_ACCEPTANCE)
        self.assertEqual(len(out.events), 1)
        self.assertEqual(out.events[0].event, QuizEventType.QUIZ_INVITATION)
        self.assertIn("Đà Nẵng", out.spoken_text)

        # Cooldown check: cannot invite again within 60s even if back in IDLE
        self.quiz_mgr.session.state = QuizSessionState.IDLE
        self.assertFalse(self.quiz_mgr.can_proactively_invite(current_ts=130.0))
        self.assertTrue(self.quiz_mgr.can_proactively_invite(current_ts=165.0))

    def test_02_user_accepts_quiz_invitation(self) -> None:
        """2. User accepts quiz invitation by voice."""
        self.quiz_mgr.create_proactive_invitation(turn_id=1, destination="Đà Nẵng", current_ts=100.0)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.WAITING_FOR_ACCEPTANCE)

        out = self.quiz_mgr.handle_user_utterance("Chơi luôn bạn ơi!", turn_id=2, active_destination="Đà Nẵng")
        self.assertTrue(out.handled)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.WAITING_FOR_ANSWER)
        self.assertEqual(len(self.quiz_mgr.session.questions), 3)
        event_types = [ev.event for ev in out.events]
        self.assertIn(QuizEventType.QUIZ_STARTED, event_types)
        self.assertIn(QuizEventType.QUIZ_QUESTION, event_types)

    def test_03_user_rejects_quiz_invitation_and_no_repeated_invite(self) -> None:
        """3. User rejects invitation; AI respects it and does not invite repeatedly."""
        self.quiz_mgr.create_proactive_invitation(turn_id=1, destination="Đà Nẵng", current_ts=100.0)
        out = self.quiz_mgr.handle_user_utterance("Thôi để sau nhé mình chưa muốn chơi", turn_id=2)

        self.assertTrue(out.handled)
        self.assertEqual(out.emotion, "calm")
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.CANCELLED)
        self.assertEqual(out.events[0].event, QuizEventType.QUIZ_CANCELLED)

        # Must never proactively invite again after user rejection
        self.assertFalse(self.quiz_mgr.can_proactively_invite(current_ts=500.0))

    def test_04_user_answers_correctly_by_voice(self) -> None:
        """4. User answers correctly by voice (both letter and semantic natural phrasing)."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, destination="Đà Nẵng")
        q = self.quiz_mgr.session.current_question
        self.assertIsNotNone(q)
        assert q is not None

        # Answer using natural spoken phrasing matching correct_answer_text
        spoken_ans = f"Mình chọn đáp án {q.correct_answer_text} nha"
        out = self.quiz_mgr.handle_user_utterance(spoken_ans, turn_id=2)

        self.assertTrue(out.handled)
        self.assertEqual(out.emotion, "excited")
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)
        self.assertEqual(self.quiz_mgr.scoring.current_streak, 1)

        result_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_ANSWER_RESULT)
        self.assertTrue(result_ev.data["is_correct"])
        self.assertEqual(result_ev.data["points_earned"], 10)

    def test_05_user_answers_incorrectly_by_voice_no_mocking(self) -> None:
        """5. User answers incorrectly by voice; AI reacts empathetically/playfully without mocking."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, destination="Đà Nẵng")
        out = self.quiz_mgr.handle_user_utterance("Mình đoán là 12 giờ trưa", turn_id=2)

        self.assertTrue(out.handled)
        self.assertIn(out.emotion, ("playful", "empathetic"))
        self.assertEqual(self.quiz_mgr.scoring.session_score, 0)
        self.assertEqual(self.quiz_mgr.scoring.current_streak, 0)

        # Ensure tone is warm and never humiliating
        forbidden_mocking = ["dốt", "kém", "ngu", "tệ quá", "sai bét"]
        for word in forbidden_mocking:
            self.assertNotIn(word, out.spoken_text.lower())

        result_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_ANSWER_RESULT)
        self.assertFalse(result_ev.data["is_correct"])

    def test_06_user_answers_by_text_and_ui_command(self) -> None:
        """6. User starts and answers quiz via typed text / UI data channel command."""
        start_out = self.quiz_mgr.handle_data_command(
            {"action": "start_quiz", "category": "FOOD_QUIZ", "difficulty": "EASY"},
            turn_id=1,
        )
        self.assertTrue(start_out.handled)
        q = self.quiz_mgr.session.current_question
        self.assertIsNotNone(q)
        assert q is not None

        ans_out = self.quiz_mgr.handle_data_command(
            {"action": "answer_quiz", "answer": q.correct_option or q.correct_answer_text},
            turn_id=2,
        )
        self.assertTrue(ans_out.handled)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)

    def test_07_user_requests_hint(self) -> None:
        """7. User requests a hint during an active question."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.GUESS_THE_PLACE)
        q = self.quiz_mgr.session.current_question
        self.assertIsNotNone(q)
        assert q is not None

        hint_out = self.quiz_mgr.handle_user_utterance("Khó quá, cho mình xin gợi ý đi!", turn_id=2)
        self.assertTrue(hint_out.handled)
        self.assertTrue(self.quiz_mgr.session.hint_used_for_current)
        self.assertEqual(hint_out.events[0].event, QuizEventType.QUIZ_HINT)
        self.assertIn(q.hint, hint_out.spoken_text)

    def test_08_user_skips_question(self) -> None:
        """8. User skips a question and advances to the next question."""
        self.quiz_mgr.start_quiz(turn_id=1)
        self.assertEqual(self.quiz_mgr.session.current_index, 0)

        skip_out = self.quiz_mgr.handle_user_utterance("Bỏ qua câu này đi, qua câu tiếp theo", turn_id=2)
        self.assertTrue(skip_out.handled)
        self.assertEqual(self.quiz_mgr.session.current_index, 1)
        event_types = [ev.event for ev in skip_out.events]
        self.assertIn(QuizEventType.QUIZ_NEXT_QUESTION, event_types)
        self.assertIn(QuizEventType.QUIZ_QUESTION, event_types)

    def test_09_user_ends_quiz(self) -> None:
        """9. User ends the quiz mid-session."""
        self.quiz_mgr.start_quiz(turn_id=1)
        end_out = self.quiz_mgr.handle_user_utterance("Thôi dừng chơi quiz nhé", turn_id=2)

        self.assertTrue(end_out.handled)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.CANCELLED)
        self.assertEqual(end_out.events[0].event, QuizEventType.QUIZ_CANCELLED)

    def test_10_ai_explains_correct_answer(self) -> None:
        """10. AI always provides a clear factual explanation after evaluating an answer."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.CULTURE_QUIZ)
        q = self.quiz_mgr.session.current_question
        self.assertIsNotNone(q)
        assert q is not None

        out = self.quiz_mgr.submit_answer(q.correct_answer_text, turn_id=2)
        exp_ev = next((ev for ev in out.events if ev.event == QuizEventType.QUIZ_EXPLANATION), None)
        self.assertIsNotNone(exp_ev)
        assert exp_ev is not None
        self.assertEqual(exp_ev.data["explanation"], q.explanation)
        self.assertIn(q.explanation, out.spoken_text)

    def test_11_avatar_emotion_reacts_to_quiz_events(self) -> None:
        """11. Avatar emotion matches each quiz event stage."""
        # Invitation -> playful
        inv_out = self.quiz_mgr.create_proactive_invitation(turn_id=1, current_ts=10.0)
        self.assertEqual(inv_out.emotion, "playful")

        # Start question -> curious
        start_out = self.quiz_mgr.start_quiz(turn_id=2)
        self.assertEqual(start_out.emotion, "curious")

        # Hint on hard question -> surprised
        q = self.quiz_mgr.session.current_question
        assert q is not None
        q.difficulty = QuizDifficulty.HARD
        hint_out = self.quiz_mgr.give_hint(turn_id=3)
        self.assertEqual(hint_out.emotion, "surprised")

        # Correct answer -> excited
        ans_out = self.quiz_mgr.submit_answer(q.correct_answer_text, turn_id=4)
        self.assertEqual(ans_out.emotion, "excited")

        # Explanation event carries 'calm'
        exp_ev = next(ev for ev in ans_out.events if ev.event == QuizEventType.QUIZ_EXPLANATION)
        self.assertEqual(exp_ev.emotion, "calm")

    async def test_12_ai_handles_barge_in_interruption_during_quiz(self) -> None:
        """12. AI handles real-time barge-in interruption while speaking a quiz question."""
        coordinator = ConversationCoordinator(conversation_id=88)
        turn_id = coordinator.start_new_turn("Chơi đố vui đi")

        async def simulated_quiz_tts():
            await asyncio.sleep(5.0)

        task = asyncio.create_task(simulated_quiz_tts())
        coordinator.register_task(task)
        await asyncio.sleep(0.01)

        # User interrupts mid-question to answer early
        latency_ms = coordinator.handle_interruption(reason="User answered quiz early via barge-in")
        self.assertLess(latency_ms, 50.0)
        self.assertFalse(coordinator.is_turn_valid(turn_id))
        await asyncio.sleep(0.01)
        self.assertTrue(task.cancelled())

    def test_13_user_starts_another_quiz_and_streak_scoring(self) -> None:
        """13. User completes a 3-question quiz (+10, +15, +15 = 40 pts) and starts another quiz."""
        self.quiz_mgr.start_quiz(turn_id=1, num_questions=3)

        # Answer all 3 questions correctly to verify streak bonus (+10, +15, +15)
        for i in range(3):
            q = self.quiz_mgr.session.current_question
            self.assertIsNotNone(q)
            assert q is not None
            out = self.quiz_mgr.submit_answer(q.correct_answer_text, turn_id=i + 2)
            if i == 2:
                self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.COMPLETED)
                self.assertEqual(out.emotion, "happy")
                comp_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_COMPLETED)
                self.assertEqual(comp_ev.data["session_score"], 40)
                self.assertEqual(comp_ev.data["total_score"], 40)

        # Start another quiz -> total_score persists across rounds, session_score resets
        second_out = self.quiz_mgr.handle_user_utterance("Chơi ván mới đi!", turn_id=6)
        self.assertTrue(second_out.handled)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.WAITING_FOR_ANSWER)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 0)
        self.assertEqual(self.quiz_mgr.scoring.total_score, 40)

    def test_14_knowledge_validation_and_subjective_challenges(self) -> None:
        """14. Knowledge validator rejects invalid factual items and accepts subjective challenges."""
        invalid_q = QuizQuestion(
            id="bad_q",
            category=QuizCategory.TRAVEL_QUIZ,
            difficulty=QuizDifficulty.EASY,
            destination="Đà Nẵng",
            question_text="Câu hỏi thiếu đáp án và giải thích?",
            options=["A. Một", "B. Hai"],
            correct_option=None,
            correct_answer_text="",
            explanation="",
        )
        self.assertFalse(QuizKnowledgeValidator.validate_question(invalid_q))

        funny_q = QuizQuestion(
            id="fun_q",
            category=QuizCategory.FUNNY_CHALLENGE,
            difficulty=QuizDifficulty.EASY,
            destination="Đà Nẵng",
            question_text="Bạn chọn ăn tôm hùm hay chè sầu?",
            explanation="Món nào cũng ngon tuyệt cú mèo!",
            is_subjective=True,
        )
        self.assertTrue(QuizKnowledgeValidator.validate_question(funny_q))
        is_ok, _ = AnswerEvaluator.evaluate_answer(funny_q, "Mình ăn hết cả hai món luôn!")
        self.assertTrue(is_ok)


if __name__ == "__main__":
    unittest.main()
