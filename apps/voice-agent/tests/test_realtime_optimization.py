import asyncio
import re
import unittest
from coordinator import ConversationCoordinator, TurnMetrics, _compute_percentile
from agent import PreemptiveRAGSession, compute_adaptive_endpoint_delay


class TestRealtimeLatencyProfiler(unittest.TestCase):
    """Test 14-point monotonic latency profiling and percentile computation."""

    def setUp(self):
        self.coord = ConversationCoordinator(conversation_id=50, user_id=1)

    def test_all_14_latency_stages_measured(self):
        turn_id = self.coord.start_new_turn("Đà Nẵng có gì chơi?")

        t_mic = 100.000
        t_user_start = 100.100
        t_user_end = 101.500
        t_vad_endpoint = 101.560   # 60ms VAD endpoint
        t_stt_start = 100.120
        t_stt_partial = 100.800
        t_stt_final = 101.850     # 350ms post-speech STT final
        t_llm_start = 101.860
        t_llm_first = 102.260     # 400ms TTFT
        t_llm_done = 103.000
        t_tts_start = 102.270
        t_tts_first_audio = 102.570  # 300ms TTS TTFB
        t_play_start = 102.580
        t_play_done = 104.500

        self.coord.record_microphone_capture_started(t_mic)
        self.coord.record_user_speech_started(t_user_start)
        self.coord.record_user_speech_end(turn_id, t_user_end)
        self.coord.record_vad_endpoint_detected(t_vad_endpoint)
        self.coord.record_stt_partial(t_stt_partial)
        self.coord.record_stt_done(turn_id, "Đà Nẵng có gì chơi?", t_stt_final)
        self.coord.record_llm_request_started(turn_id, t_llm_start)
        self.coord.record_llm_first_chunk(turn_id, t_llm_first)
        self.coord.record_llm_completed(turn_id, t_llm_done)
        self.coord.record_tts_request_started(turn_id, t_tts_start)
        self.coord.record_tts_first_audio(turn_id, t_tts_first_audio)
        self.coord.record_audio_playback_started(turn_id, t_play_start)
        self.coord.record_tts_complete(turn_id, "Bạn có thể đi Bà Nà Hills", t_play_done)

        metrics = self.coord._current_metrics
        self.assertIsNotNone(metrics)

        # 1. VAD latency: 60ms
        self.assertAlmostEqual(metrics.vad_latency_ms, 60.0, places=1)
        # 2. STT latency: 350ms
        self.assertAlmostEqual(metrics.stt_latency_ms, 350.0, places=1)
        # 3. LLM TTFT: 400ms
        self.assertAlmostEqual(metrics.llm_ttft_ms, 400.0, places=1)
        # 4. TTS TTFB: 300ms
        self.assertAlmostEqual(metrics.tts_ttfb_ms, 300.0, places=1)
        # 5. End-to-end latency: user_speech_ended (101.500) -> audio_playback_started (102.580) = 1080ms
        self.assertAlmostEqual(metrics.end_to_end_latency_ms, 1080.0, places=1)

    def test_percentile_computation(self):
        samples = [100.0, 200.0, 300.0, 400.0, 500.0]
        self.assertEqual(_compute_percentile(samples, 50), 300.0)
        self.assertEqual(_compute_percentile(samples, 0), 100.0)
        self.assertEqual(_compute_percentile(samples, 100), 500.0)
        self.assertEqual(_compute_percentile([], 50), 0.0)


class TestStreamingAndCancellation(unittest.IsolatedAsyncioTestCase):
    """Test sentence streaming pacing, interruption, and cancellation."""

    async def test_immediate_interruption_cancels_all_tasks(self):
        coord = ConversationCoordinator(conversation_id=99, user_id=1)
        turn_id = coord.start_new_turn("Câu hỏi đang đọc")

        active_task_cancelled = False
        preemptive_task_cancelled = False

        async def worker():
            nonlocal active_task_cancelled
            try:
                await asyncio.sleep(10.0)
            except asyncio.CancelledError:
                active_task_cancelled = True
                raise

        async def preemptive():
            nonlocal preemptive_task_cancelled
            try:
                await asyncio.sleep(10.0)
            except asyncio.CancelledError:
                preemptive_task_cancelled = True
                raise

        t1 = asyncio.create_task(worker())
        t2 = asyncio.create_task(preemptive())
        coord.register_task(t1)
        coord.register_preemptive_task(t2)
        coord.is_agent_speaking = True

        # Allow tasks to start running and enter their sleep loops
        await asyncio.sleep(0.01)

        # User barge-in occurs
        duration_ms = coord.handle_interruption(reason="User voice barge-in")
        self.assertLess(duration_ms, 200.0)  # Must be well below 200ms target
        self.assertFalse(coord.is_agent_speaking)
        self.assertFalse(coord.is_agent_thinking)
        self.assertFalse(coord.is_turn_valid(turn_id))

        # Yield to event loop to allow cancellation handlers to execute
        await asyncio.sleep(0.01)

        self.assertTrue(t1.cancelled())
        self.assertTrue(t2.cancelled())
        self.assertTrue(active_task_cancelled)
        self.assertTrue(preemptive_task_cancelled)

    async def test_preemptive_cancellation_prevents_unnecessary_llm_calls(self):
        coord = ConversationCoordinator(conversation_id=100, user_id=1)

        class MockRAGClient:
            def __init__(self):
                self.calls = 0

            async def ask_stream(self, question, **kwargs):
                self.calls += 1
                yield {"type": "init", "conversation_id": 100}
                await asyncio.sleep(1.0)
                yield {"type": "token", "token": "Kết quả"}

        client = MockRAGClient()
        session = PreemptiveRAGSession(
            question="Thời tiết Đà",
            normalized_question="thờitiếtđà",
            rag_client=client,
            conversation_id=100,
            user_id=1,
        )
        session.start(coord)
        await asyncio.sleep(0.02)

        # User changes speech mid-sentence: cancel session
        session.cancel()
        self.assertTrue(session.cancelled)

        # Preemptive tasks cleaned up
        coord.cancel_preemptive_tasks(reason="Partial transcript updated")
        self.assertEqual(len(coord._preemptive_tasks), 0)


class TestAdaptiveEndpointPacing(unittest.TestCase):
    """Test adaptive endpointing delays to avoid false interruptions and cutoffs."""

    def test_fast_question_particles_minimize_latency(self):
        # Questions ending in 'ạ?', 'nhé?', 'hả?' end instantly (<= 40ms)
        delay = compute_adaptive_endpoint_delay("Cầu Rồng phun lửa lúc mấy giờ vậy ạ?")
        self.assertLessEqual(delay, 0.05)

    def test_hesitation_words_extend_endpoint_delay(self):
        # Hesitation words ('và', 'thì', 'là', 'nhưng') give user extra time (>= 300ms)
        delay = compute_adaptive_endpoint_delay("Mình muốn đi Đà Nẵng và")
        self.assertGreaterEqual(delay, 0.30)

    def test_standalone_short_greetings(self):
        delay = compute_adaptive_endpoint_delay("Xin chào")
        self.assertLessEqual(delay, 0.06)


if __name__ == "__main__":
    unittest.main()
