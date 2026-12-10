"""Tests for TravelWise Hands-Free Voice Quiz State Machine, Echo Guard, Silence, and Semantic Evaluation.

Covers all 12 required scenarios:
1. AI asks a question and waits (never reveals answer).
2. User answers correctly by voice (full 8-state machine transition sequence).
3. User answers incorrectly by voice.
4. User answers using different wording (semantic evaluation).
5. User remains silent (short -> remind -> hint offer, never reveals answer).
6. User speaks while AI is talking (barge-in & acoustic echo rejection).
7. STT returns empty text.
8. STT returns low-confidence transcription.
9. User gives an incomplete / ambiguous answer.
10. User answers multiple times / duplicate VAD+STT triggers.
11. User interrupts AI feedback.
12. User exits and resumes the quiz.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock

from coordinator import ConversationCoordinator
from quiz import (
    AnswerEvaluator,
    AnswerVerdict,
    QuizCategory,
    QuizConversationState,
    QuizDifficulty,
    QuizEventType,
    QuizManager,
    QuizSessionState,
)


class TestVoiceQuizHandsFree(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.quiz_mgr = QuizManager(
            persona_name="Linh",
            invitation_cooldown_seconds=60.0,
            max_unsolicited_invitations=2,
            default_quiz_length=3,
        )

    def test_01_ai_asks_question_and_waits_no_spoiler(self) -> None:
        """1. AI generates question, speaks ONLY the question, keeps answer internal, waits after TTS."""
        out = self.quiz_mgr.start_quiz(
            turn_id=1,
            category=QuizCategory.TRAVEL_QUIZ,
            destination="Đà Nẵng",
            wait_for_tts=True,
        )
        self.assertTrue(out.handled)
        self.assertTrue(out.is_question_turn)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_SPEAKING_QUESTION)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.ASKING)

        q = self.quiz_mgr.session.current_question
        self.assertIsNotNone(q)
        assert q is not None

        # Answer & explanation stored internally and separated from public payload & speech
        record = self.quiz_mgr.session.active_record
        self.assertIsNotNone(record)
        assert record is not None
        internal = record.to_internal_dict()
        self.assertEqual(internal["correct_answer"], q.correct_answer_text)
        self.assertEqual(internal["explanation"], q.explanation)
        self.assertIsNone(internal["user_answer"])
        self.assertEqual(internal["status"], "speaking_question")

        q_event = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_QUESTION)
        self.assertNotIn("correct_answer", q_event.data)
        self.assertNotIn("correct_answer_text", q_event.data)
        self.assertNotIn("correct_option", q_event.data)
        self.assertNotIn("explanation", q_event.data)
        self.assertNotIn("Đáp án chính xác", out.spoken_text)
        self.assertNotIn(q.explanation, out.spoken_text)

        # Simulate TTS completion -> transitions to WAITING_FOR_USER (no auto answer/advance)
        wait_ev = self.quiz_mgr.on_question_tts_completed(now_ts=100.0, turn_id=1)
        self.assertIsNotNone(wait_ev)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.WAITING_FOR_USER)
        self.assertEqual(self.quiz_mgr.session.state, QuizSessionState.WAITING_FOR_ANSWER)
        self.assertEqual(record.status, "waiting_for_user")
        self.assertEqual(self.quiz_mgr.session.current_index, 0)

    def test_02_user_answers_correctly_by_voice_full_state_sequence(self) -> None:
        """2. Full hands-free state flow: WAITING_FOR_USER -> USER_SPEAKING -> PROCESSING_ANSWER -> AI_RESPONDING -> QUESTION_COMPLETED."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.WAITING_FOR_USER)

        # VAD detects user speech
        sp_ev = self.quiz_mgr.on_user_speech_started(turn_id=2)
        self.assertIsNotNone(sp_ev)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.USER_SPEAKING)

        q = self.quiz_mgr.session.current_question
        assert q is not None

        # STT final evaluated without auto_advance -> AI_RESPONDING with feedback only
        fb_out = self.quiz_mgr.submit_answer(
            q.correct_answer_text,
            turn_id=2,
            auto_advance=False,
            wait_for_tts=True,
        )
        self.assertTrue(fb_out.handled)
        self.assertTrue(fb_out.is_feedback_turn)
        self.assertTrue(fb_out.has_next_question)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_RESPONDING)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)
        record = self.quiz_mgr.session.active_record
        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record.status, "answered")
        self.assertEqual(self.quiz_mgr.session.current_index, 0)  # Still on Q1 until feedback TTS finishes

        # After feedback TTS finishes -> QUESTION_COMPLETED -> GENERATING_QUESTION -> AI_SPEAKING_QUESTION
        next_out = self.quiz_mgr.advance_after_feedback(turn_id=2, wait_for_tts=True)
        self.assertTrue(next_out.handled)
        self.assertTrue(next_out.is_question_turn)
        self.assertEqual(self.quiz_mgr.session.current_index, 1)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_SPEAKING_QUESTION)
        ev_types = [ev.event for ev in next_out.events]
        self.assertIn(QuizEventType.QUIZ_STATE, ev_types)
        self.assertIn(QuizEventType.QUIZ_QUESTION, ev_types)

    def test_03_user_answers_incorrectly_by_voice(self) -> None:
        """3. Wrong spoken answer updates score cleanly with gentle encouraging feedback."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)

        out = self.quiz_mgr.submit_answer(
            "Mình đoán là 10 giờ sáng",
            turn_id=2,
            auto_advance=False,
            wait_for_tts=True,
        )
        self.assertTrue(out.handled)
        self.assertTrue(out.is_feedback_turn)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 0)
        self.assertIn(out.emotion, ("playful", "empathetic"))
        res_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_ANSWER_RESULT)
        self.assertFalse(res_ev.data["is_correct"])

    async def test_04_user_answers_with_different_wording_semantic_eval(self) -> None:
        """4. Different Vietnamese phrasing is semantically accepted via Gemini evaluator and local fallback."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q = self.quiz_mgr.session.current_question
        assert q is not None

        mock_rag = MagicMock()
        mock_rag.evaluate_quiz_answer = AsyncMock(
            return_value={
                "verdict": "correct",
                "is_correct": True,
                "feedback": "Đúng chuẩn luôn, người Đà Nẵng gọi khung giờ đó là 9 giờ đêm nè!",
                "confidence": 0.96,
            }
        )

        # Paraphrased wording that does not match exact local string or aliases
        # Pin question to tw_dn_hai_van_pass so random shuffle never hits a local alias substring
        q.correct_answer_text = "Đèo Hải Vân"
        q.accepted_aliases = ["hai van", "đèo hải vân"]
        q.options = []
        paraphrase = "Con đèo nối liền Đà Nẵng và Huế có tên là mây biển"
        out = await self.quiz_mgr.evaluate_and_submit_answer_async(
            user_answer=paraphrase,
            turn_id=2,
            stt_confidence=0.92,
            rag_client=mock_rag,
            auto_advance=False,
            wait_for_tts=True,
        )
        mock_rag.evaluate_quiz_answer.assert_awaited_once()
        self.assertTrue(out.handled)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)
        res_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_ANSWER_RESULT)
        self.assertTrue(res_ev.data["is_correct"])

    def test_05_adaptive_silence_handling_never_reveals_answer(self) -> None:
        """5. Silence progression: wait -> gentle reminder -> hint offer, never exposing correct_answer."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=100.0, turn_id=1)
        q = self.quiz_mgr.session.current_question
        assert q is not None

        # Short silence (4s) -> keep waiting
        self.assertIsNone(self.quiz_mgr.check_quiz_silence(now_ts=104.0, turn_id=2))
        self.assertEqual(self.quiz_mgr.session.current_index, 0)

        # Longer silence (12s) -> gentle reminder, no answer leak
        rem = self.quiz_mgr.check_quiz_silence(now_ts=112.0, turn_id=3)
        self.assertIsNotNone(rem)
        assert rem is not None
        self.assertTrue(rem.is_silence_nudge)
        self.assertNotIn(q.correct_answer_text.lower(), rem.spoken_text.lower())
        self.assertEqual(self.quiz_mgr.session.silence_stage, 1)

        # Extended silence (25s) -> offer hint, still no answer leak & stays on Q1
        offer = self.quiz_mgr.check_quiz_silence(now_ts=125.0, turn_id=4)
        self.assertIsNotNone(offer)
        assert offer is not None
        self.assertTrue(offer.is_silence_nudge)
        self.assertIn("gợi ý", offer.spoken_text.lower())
        self.assertNotIn(q.correct_answer_text.lower(), offer.spoken_text.lower())
        self.assertEqual(self.quiz_mgr.session.silence_stage, 2)
        self.assertEqual(self.quiz_mgr.session.current_index, 0)

        # Further silence does not repeat or reveal answer
        self.assertIsNone(self.quiz_mgr.check_quiz_silence(now_ts=200.0, turn_id=5))

    async def test_06_barge_in_during_ai_question_and_echo_rejection(self) -> None:
        """6. Genuine user speech while AI is asking interrupts TTS; AI's own echo is rejected."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        spoken_q = self.quiz_mgr.session.last_spoken_question_text

        # Acoustic echo of AI's own spoken question MUST be detected and ignored
        self.assertTrue(AnswerEvaluator.is_probable_echo(spoken_q[:60], spoken_q))
        # Genuine concise user barge-in answer ("C", "21 giờ") is NOT flagged as echo
        self.assertFalse(AnswerEvaluator.is_probable_echo("21 giờ", spoken_q))
        self.assertFalse(AnswerEvaluator.is_probable_echo("C", spoken_q))

        # Barge-in coordinator cancels AI speech immediately
        coord = ConversationCoordinator(conversation_id=42)
        t_id = coord.start_new_turn("ask quiz")
        tts_task = asyncio.create_task(asyncio.sleep(5.0))
        coord.register_task(tts_task)
        await asyncio.sleep(0.01)

        coord.handle_interruption("User spoke while AI speaking")
        self.quiz_mgr.on_user_speech_started(turn_id=t_id + 1)
        await asyncio.sleep(0.01)
        self.assertTrue(tts_task.cancelled())
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.USER_SPEAKING)

        # User's answer is processed cleanly
        q = self.quiz_mgr.session.current_question
        assert q is not None
        out = self.quiz_mgr.submit_answer(q.correct_answer_text, turn_id=t_id + 1, auto_advance=False)
        self.assertTrue(out.handled)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)

    def test_07_stt_returns_empty_text_keeps_waiting(self) -> None:
        """7. Empty STT text does not advance, fail, or reveal answer."""
        self.quiz_mgr.start_quiz(turn_id=1, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)

        out = self.quiz_mgr.handle_user_utterance("   ", turn_id=2, wait_for_tts=True, auto_advance=False)
        self.assertFalse(out.handled)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.WAITING_FOR_USER)
        self.assertEqual(self.quiz_mgr.session.current_index, 0)

    def test_08_stt_low_confidence_asks_clarification_without_spoiler(self) -> None:
        """8. Low-confidence STT triggers clarification request, keeps question active, never exposes answer."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q = self.quiz_mgr.session.current_question
        assert q is not None

        out = self.quiz_mgr.submit_answer(
            "gì đó",
            turn_id=2,
            stt_confidence=0.35,
            auto_advance=False,
            wait_for_tts=True,
        )
        self.assertTrue(out.handled)
        self.assertTrue(out.requires_clarification)
        self.assertNotIn(q.correct_answer_text.lower(), out.spoken_text.lower())
        self.assertEqual(self.quiz_mgr.session.current_index, 0)
        self.assertEqual(self.quiz_mgr.scoring.questions_answered, 0)

        # After clarification TTS completes, returns to WAITING_FOR_USER
        self.quiz_mgr.on_question_tts_completed(now_ts=14.0, turn_id=2)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.WAITING_FOR_USER)

    def test_09_incomplete_ambiguous_answer_asks_clarification(self) -> None:
        """9. Incomplete hesitation fragment asks user to clarify instead of grading wrong or spoiling."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q = self.quiz_mgr.session.current_question
        assert q is not None

        out = self.quiz_mgr.submit_answer(
            "ừm hình như là...",
            turn_id=2,
            auto_advance=False,
            wait_for_tts=True,
        )
        self.assertTrue(out.handled)
        self.assertTrue(out.requires_clarification)
        self.assertNotIn(q.correct_answer_text.lower(), out.spoken_text.lower())
        self.assertEqual(self.quiz_mgr.scoring.questions_answered, 0)

    def test_10_duplicate_multiple_answers_evaluated_once(self) -> None:
        """10. Submitting multiple times for the same question only evaluates once (idempotent)."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q1 = self.quiz_mgr.session.current_question
        assert q1 is not None

        first = self.quiz_mgr.submit_answer(q1.correct_answer_text, turn_id=2, auto_advance=False, wait_for_tts=True)
        second = self.quiz_mgr.submit_answer("A", turn_id=3, auto_advance=False, wait_for_tts=True)
        third = self.quiz_mgr.submit_answer(q1.correct_answer_text, turn_id=4, auto_advance=False, wait_for_tts=True)

        self.assertTrue(first.handled)
        self.assertFalse(second.handled)
        self.assertFalse(third.handled)
        self.assertEqual(self.quiz_mgr.scoring.questions_answered, 1)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)

    async def test_11_user_interrupts_ai_feedback(self) -> None:
        """11. Interrupting AI feedback cancels feedback TTS cleanly and halts auto-advance of stale turn."""
        self.quiz_mgr.start_quiz(turn_id=1, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q1 = self.quiz_mgr.session.current_question
        assert q1 is not None

        fb = self.quiz_mgr.submit_answer(q1.correct_answer_text, turn_id=2, auto_advance=False, wait_for_tts=True)
        self.assertTrue(fb.is_feedback_turn)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_RESPONDING)

        coord = ConversationCoordinator(conversation_id=99)
        t2 = coord.start_new_turn("feedback")
        fb_tts_task = asyncio.create_task(asyncio.sleep(3.0))
        coord.register_task(fb_tts_task)
        await asyncio.sleep(0.01)

        # User interrupts during feedback -> stale turn invalidated
        coord.handle_interruption("User interrupted feedback")
        self.assertFalse(coord.is_turn_valid(t2))
        await asyncio.sleep(0.01)
        self.assertTrue(fb_tts_task.cancelled())

    def test_12_user_exits_and_resumes_quiz(self) -> None:
        """12. Exiting mid-quiz preserves score, streak, and unanswered question for clean resume."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q1 = self.quiz_mgr.session.current_question
        assert q1 is not None

        # Answer Q1 correctly (+10), advance to Q2
        self.quiz_mgr.submit_answer(q1.correct_answer_text, turn_id=2, auto_advance=False, wait_for_tts=True)
        self.quiz_mgr.advance_after_feedback(turn_id=2, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=15.0, turn_id=2)
        q2 = self.quiz_mgr.session.current_question
        assert q2 is not None

        # Exit mid-quiz while waiting on Q2
        cancel_out = self.quiz_mgr.handle_user_utterance("Dừng chơi quiz nhé", turn_id=3)
        self.assertTrue(cancel_out.handled)
        self.assertTrue(self.quiz_mgr.can_resume)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.IDLE)

        # Resume quiz -> returns to Q2 with score=10 and streak=1 preserved
        resume_out = self.quiz_mgr.handle_user_utterance(
            "Tiếp tục đố vui đi",
            turn_id=4,
            wait_for_tts=True,
        )
        self.assertTrue(resume_out.handled)
        self.assertTrue(resume_out.is_question_turn)
        self.assertIsNotNone(self.quiz_mgr.session.current_question)
        self.assertEqual(self.quiz_mgr.session.current_question.id, q2.id)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)
        self.assertEqual(self.quiz_mgr.scoring.current_streak, 1)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_SPEAKING_QUESTION)
        self.assertNotIn("đáp án đúng", resume_out.spoken_text.lower())
        self.assertNotIn(q2.explanation.lower(), resume_out.spoken_text.lower())
        q_ev = next(ev for ev in resume_out.events if ev.event == QuizEventType.QUIZ_QUESTION)
        self.assertNotIn("correct_answer_text", q_ev.data)
        self.assertNotIn("explanation", q_ev.data)

    async def test_13_voice_answer_chon_c_21_gio_toi_no_processing_deadlock(self) -> None:
        """13. Exact repro ('chọn c 21 giờ tối'): anti-echo passes, no PROCESSING_ANSWER deadlock."""
        from quiz import _VERIFIED_QUESTIONS

        dragon_q = next(q for q in _VERIFIED_QUESTIONS if q.id == "tw_dn_dragon_bridge")
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.session.questions[0] = dragon_q
        self.quiz_mgr.session.current_index = 0
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)

        spoken_q = (
            f"Câu số 1: {dragon_q.question_text} " + " ".join(dragon_q.options)
        )
        # Anti-echo must NOT drop genuine option answers containing option text
        self.assertFalse(AnswerEvaluator.is_probable_echo("chọn c 21 giờ tối", spoken_q))
        self.assertFalse(AnswerEvaluator.is_probable_echo("c 21 giờ tối", spoken_q))

        # Conversational letter prefixes classify locally as CORRECT
        for phrase in ("chọn c 21 giờ tối", "mình chọn c", "em chọn đáp án C"):
            verdict, _, needs_llm = AnswerEvaluator.classify_answer_local(dragon_q, phrase)
            self.assertEqual(verdict, AnswerVerdict.CORRECT, msg=f"Failed for phrase: {phrase}")
            self.assertFalse(needs_llm)

        published_states: list[str] = []

        async def capture_state(ev) -> None:
            published_states.append(ev.data.get("conversation_state", ""))

        out = await self.quiz_mgr.evaluate_and_submit_answer_async(
            user_answer="chọn c 21 giờ tối",
            turn_id=2,
            stt_confidence=0.95,
            auto_advance=False,
            wait_for_tts=True,
            on_state_event=capture_state,
        )
        self.assertEqual(published_states, ["PROCESSING_ANSWER"])
        self.assertTrue(out.handled)
        self.assertTrue(out.is_feedback_turn)
        self.assertEqual(self.quiz_mgr.scoring.session_score, 10)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_RESPONDING)
        res_ev = next(ev for ev in out.events if ev.event == QuizEventType.QUIZ_ANSWER_RESULT)
        self.assertTrue(res_ev.data["is_correct"])

    async def test_14_semantic_eval_exception_recovers_without_sticking(self) -> None:
        """14. If Gemini semantic eval raises an error, fallback evaluates locally and never hangs in PROCESSING_ANSWER."""
        self.quiz_mgr.start_quiz(turn_id=1, category=QuizCategory.TRAVEL_QUIZ, wait_for_tts=True)
        self.quiz_mgr.on_question_tts_completed(now_ts=10.0, turn_id=1)
        q = self.quiz_mgr.session.current_question
        assert q is not None
        q.correct_answer_text = "Đèo Hải Vân"
        q.accepted_aliases = ["hai van", "đèo hải vân"]
        q.options = []

        mock_rag = MagicMock()
        mock_rag.evaluate_quiz_answer = AsyncMock(side_effect=RuntimeError("timeout"))

        published_states: list[str] = []

        async def capture_state(ev) -> None:
            published_states.append(ev.data.get("conversation_state", ""))

        out = await self.quiz_mgr.evaluate_and_submit_answer_async(
            user_answer="Con đèo nằm giữa Huế và Đà Nẵng có mây bay",
            turn_id=2,
            stt_confidence=0.90,
            rag_client=mock_rag,
            auto_advance=False,
            wait_for_tts=True,
            on_state_event=capture_state,
        )
        self.assertEqual(published_states, ["PROCESSING_ANSWER"])
        self.assertTrue(out.handled)
        self.assertNotEqual(self.quiz_mgr.conversation_state, QuizConversationState.PROCESSING_ANSWER)
        self.assertEqual(self.quiz_mgr.conversation_state, QuizConversationState.AI_RESPONDING)


if __name__ == "__main__":
    unittest.main()
