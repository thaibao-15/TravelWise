"""Tests for Gemini semantic quiz answer evaluation endpoint and no-spoiler prompts."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.routes.rag import evaluate_quiz_answer_semantic
from app.rag.prompt import RAG_SYSTEM_INSTRUCTION, RAG_VOICE_SYSTEM_INSTRUCTION
from app.schemas.rag import QuizEvaluateRequest


class TestQuizSemanticEvaluationAPI(unittest.IsolatedAsyncioTestCase):
    def test_prompts_enforce_no_answer_spoiler_when_asking_quiz(self) -> None:
        self.assertIn("TUYỆT ĐỐI KHÔNG", RAG_SYSTEM_INSTRUCTION)
        self.assertIn("Đố vui", RAG_SYSTEM_INSTRUCTION)
        self.assertIn("ĐỐ VUI", RAG_VOICE_SYSTEM_INSTRUCTION)
        self.assertIn("TUYỆT ĐỐI KHÔNG tự nối tiếp", RAG_VOICE_SYSTEM_INSTRUCTION)

    async def test_semantic_correct_paraphrase(self) -> None:
        req = QuizEvaluateRequest(
            question="Cầu Rồng Đà Nẵng phun lửa lúc mấy giờ cuối tuần?",
            correct_answer="21 giờ tối",
            explanation="Cầu Rồng phun lửa lúc 21h00.",
            user_answer="Tầm chín giờ đêm sau bữa tối",
            options=["A. 19 giờ", "B. 20 giờ", "C. 21 giờ", "D. 22 giờ"],
            stt_confidence=0.92,
        )
        fake_llm = SimpleNamespace(
            ainvoke=AsyncMock(
                return_value=SimpleNamespace(
                    content='{"verdict": "correct", "is_correct": true, "feedback": "Chuẩn luôn, 9 giờ đêm chính là 21 giờ tối đó!", "confidence": 0.96}'
                )
            )
        )
        with patch("app.api.routes.rag.get_chat_llm", return_value=fake_llm):
            res = await evaluate_quiz_answer_semantic(req)

        self.assertEqual(res.verdict, "correct")
        self.assertTrue(res.is_correct)
        self.assertIn("21 giờ", res.feedback)

    async def test_low_stt_confidence_returns_clarify_without_leaking_answer(self) -> None:
        req = QuizEvaluateRequest(
            question="Cầu Rồng Đà Nẵng phun lửa lúc mấy giờ cuối tuần?",
            correct_answer="21 giờ tối",
            user_answer="hả gì đó",
            stt_confidence=0.32,
        )
        res = await evaluate_quiz_answer_semantic(req)
        self.assertEqual(res.verdict, "clarify")
        self.assertFalse(res.is_correct)
        self.assertNotIn("21 giờ", res.feedback)

    async def test_incomplete_verdict_strips_accidental_answer_leak(self) -> None:
        req = QuizEvaluateRequest(
            question="Cầu nào có đôi bàn tay khổng lồ ở Bà Nà Hills?",
            correct_answer="Cầu Vàng",
            user_answer="Hình như là cái cầu...",
            stt_confidence=0.88,
        )
        fake_llm = SimpleNamespace(
            ainvoke=AsyncMock(
                return_value=SimpleNamespace(
                    content='{"verdict": "incomplete", "is_correct": true, "feedback": "Ý bạn là Cầu Vàng phải không?", "confidence": 0.6}'
                )
            )
        )
        with patch("app.api.routes.rag.get_chat_llm", return_value=fake_llm):
            res = await evaluate_quiz_answer_semantic(req)

        self.assertEqual(res.verdict, "incomplete")
        self.assertFalse(res.is_correct)
        self.assertNotIn("Cầu Vàng", res.feedback)


if __name__ == "__main__":
    unittest.main()
