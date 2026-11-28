"""Comprehensive Real-Time Latency Benchmark & Scenario Test Suite for TravelWise Voice AI.

Measures & Validates:
1. 14-Timestamp Monotonic Latency Profiler & P50/P95/P99 aggregation.
2. Context-Aware Adaptive VAD Endpointing across 5 speaking styles (fast, slow, hesitation, standalone, normal).
3. Preemptive Generation (Speculative RAG HIT on matching partial vs safe CANCELLATION on changed partial).
4. Barge-in Interruption cancellation latency (20 trials, P50/P95/P99 <= 200ms target).
5. Live Blaze AI Persistent WebSocket TTS TTFB (pre-warmed persistent connection across multiple sentences).
6. End-to-End Streaming Voice Pipeline (VAD + Preemptive RAG Stream + Early Sentence Pacer + Warm Blaze TTS) P50/P95/P99.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import PreemptiveRAGSession, compute_adaptive_endpoint_delay
from blaze import BlazeTTS
from config import config
from coordinator import ConversationCoordinator, _compute_percentile
from services.rag_client import TravelWiseRAGClient


async def benchmark_interruption_latency(trials: int = 20) -> dict:
    """Measure interruption cancellation duration (including active & preemptive tasks) across multiple trials."""
    coord = ConversationCoordinator(conversation_id=101, user_id=1)
    latencies = []

    for i in range(trials):
        turn_id = coord.start_new_turn(f"Question trial {i}")
        dummy_task = asyncio.create_task(asyncio.sleep(10.0), name=f"DummyActive-{i}")
        preemptive_task = asyncio.create_task(asyncio.sleep(10.0), name=f"DummyPreemptive-{i}")
        coord.register_task(dummy_task)
        coord.register_preemptive_task(preemptive_task)
        coord.is_agent_speaking = True

        t0 = time.perf_counter()
        cancellation_ms = coord.handle_interruption(reason="Simulated user barge-in")
        t1 = time.perf_counter()
        wall_ms = (t1 - t0) * 1000
        latencies.append(max(cancellation_ms, wall_ms))
        await asyncio.sleep(0)
        assert dummy_task.cancelled() or dummy_task.done()
        assert preemptive_task.cancelled() or preemptive_task.done()

    return {
        "p50": round(_compute_percentile(latencies, 50), 3),
        "p95": round(_compute_percentile(latencies, 95), 3),
        "p99": round(_compute_percentile(latencies, 99), 3),
        "min": round(min(latencies), 3),
        "max": round(max(latencies), 3),
        "avg": round(sum(latencies) / len(latencies), 3),
        "trials": trials,
    }


def verify_adaptive_endpointing_scenarios() -> dict:
    """Verify Context-Aware VAD Endpointing across slow, fast, mid-sentence thinking, and standard utterances."""
    scenarios = {
        "fast_question_particle": (
            "Cầu Rồng Đà Nẵng phun lửa mấy giờ vậy ạ?",
            compute_adaptive_endpoint_delay("Cầu Rồng Đà Nẵng phun lửa mấy giờ vậy ạ?"),
        ),
        "mid_sentence_hesitation": (
            "Mình muốn tạo lịch trình đi Đà Nẵng và",
            compute_adaptive_endpoint_delay("Mình muốn tạo lịch trình đi Đà Nẵng và"),
        ),
        "slow_speaker_short_fragment": (
            "Đà Nẵng",
            compute_adaptive_endpoint_delay("Đà Nẵng"),
        ),
        "standalone_greeting": (
            "Xin chào",
            compute_adaptive_endpoint_delay("Xin chào"),
        ),
        "standard_complete_clause": (
            "Gợi ý giúp mình quán hải sản ngon gần biển Mỹ Khê",
            compute_adaptive_endpoint_delay("Gợi ý giúp mình quán hải sản ngon gần biển Mỹ Khê"),
        ),
    }
    assert scenarios["fast_question_particle"][1] <= 0.04
    assert scenarios["mid_sentence_hesitation"][1] >= 0.35
    assert scenarios["slow_speaker_short_fragment"][1] >= 0.20
    assert scenarios["standalone_greeting"][1] <= 0.05
    assert scenarios["standard_complete_clause"][1] <= 0.08
    return {k: round(v[1] * 1000, 1) for k, v in scenarios.items()}


async def verify_preemptive_generation_safety() -> dict:
    """Test PreemptiveRAGSession HIT savings and safe cancellation when user changes their mind mid-sentence."""

    class FakeFastRAGClient:
        async def ask_stream(self, question: str, **kwargs) -> AsyncGenerator[Dict[str, Any], None]:
            await asyncio.sleep(0.05)
            yield {"type": "init", "conversation_id": 888}
            await asyncio.sleep(0.12)
            yield {"type": "token", "token": "Chùa Linh Ứng nằm trên bán đảo Sơn Trà, "}
            await asyncio.sleep(0.04)
            yield {"type": "token", "token": "nổi tiếng với tượng Phật Bà Quan Âm cao 67 mét."}
            yield {"type": "done", "conversation_id": 888}

    coord = ConversationCoordinator(conversation_id=888, user_id=1)
    fake_client = FakeFastRAGClient()

    # Scenario A: User changes mind mid-sentence -> Preemptive session MUST be cancelled cleanly
    s_changed = PreemptiveRAGSession(
        question="Tạo lịch trình đi Đà Nẵng",
        normalized_question="tạolịchtrìnhđiđànẵng",
        rag_client=fake_client,  # type: ignore[arg-type]
        conversation_id=888,
        user_id=1,
    )
    s_changed.start(coord)
    await asyncio.sleep(0.06)
    s_changed.cancel()
    assert s_changed.cancelled is True

    # Scenario B: User finishes sentence matching partial -> Preemptive session is already warm!
    s_hit = PreemptiveRAGSession(
        question="Chùa Linh Ứng có gì đặc biệt",
        normalized_question="chùalinhứngcógìđặcbiệt",
        rag_client=fake_client,  # type: ignore[arg-type]
        conversation_id=888,
        user_id=1,
    )
    s_hit.start(coord)
    # Simulate user finishing last syllable + 200ms VAD window while preemptive stream runs
    await asyncio.sleep(0.19)
    t_speech_end = time.perf_counter()
    tokens = []
    first_token_wait_ms = None
    async for ev in s_hit.iter_events():
        if ev.get("type") == "token":
            if first_token_wait_ms is None:
                first_token_wait_ms = (time.perf_counter() - t_speech_end) * 1000
            tokens.append(ev.get("token", ""))
    assert len(tokens) == 2
    assert first_token_wait_ms is not None and first_token_wait_ms < 20.0
    return {
        "cancelled_on_mind_change": s_changed.cancelled,
        "preemptive_hit_post_vad_ttft_ms": round(first_token_wait_ms, 2),
    }


async def benchmark_tts_ttfb_live_warm() -> dict:
    """Measure live Blaze TTS Time-To-First-Byte on pre-warmed persistent WebSocket."""
    if not config.BLAZE_API_KEY:
        return {"skipped": True, "reason": "BLAZE_API_KEY not configured"}

    tts = BlazeTTS()
    sample_sentences = [
        "Dạ chào bạn, mình là Linh AI đây!",
        "Đà Nẵng hôm nay trời nắng đẹp, rất hợp để dạo biển Mỹ Khê.",
        "Buổi tối bạn có thể ghé xem Cầu Rồng phun lửa lúc 21 giờ nhé.",
        "Bạn có muốn Linh gợi ý thêm quán hải sản tươi ngon gần đó không?",
        "Nếu cần lên lịch trình chi tiết từng ngày, bạn cứ bảo Linh nha!",
    ]

    ttfb_list = []
    try:
        # 1. Pre-warm persistent WebSocket (simulating entrypoint room join pre-warm)
        t_conn0 = time.perf_counter()
        await tts.get_or_connect_ws()
        # Prime the connection once so TLS + server worker session is hot
        prime_stream = tts.synthesize("Dạ.")
        async for _ in prime_stream:
            pass
        prewarm_ms = (time.perf_counter() - t_conn0) * 1000

        # 2. Measure warm conversational turn TTFB across 5 sentences
        for s in sample_sentences:
            t0 = time.perf_counter()
            stream = tts.synthesize(s)
            async for _ in stream:
                ttfb_list.append((time.perf_counter() - t0) * 1000)
                break
            # Drain remaining frames of sentence so persistent socket is ready for next
            async for _ in stream:
                pass
        await tts.aclose()
    except Exception as exc:
        return {"error": str(exc), "ttfb_list": ttfb_list}

    if not ttfb_list:
        return {"count": 0}

    return {
        "prewarm_ms": round(prewarm_ms, 1),
        "p50": round(_compute_percentile(ttfb_list, 50), 1),
        "p95": round(_compute_percentile(ttfb_list, 95), 1),
        "p99": round(_compute_percentile(ttfb_list, 99), 1),
        "min": round(min(ttfb_list), 1),
        "max": round(max(ttfb_list), 1),
        "avg": round(sum(ttfb_list) / len(ttfb_list), 1),
        "samples": len(ttfb_list),
    }


async def benchmark_live_e2e_streaming_turns() -> dict:
    """Measure live end-to-end streaming latency (Preemptive RAG Stream + Early Sentence Split + Warm Blaze TTS)."""
    if not config.BLAZE_API_KEY:
        return {"skipped": True}

    rag_client = TravelWiseRAGClient(base_url=config.BACKEND_API_URL)
    tts = BlazeTTS()
    rag_client.get_client()

    try:
        await tts.get_or_connect_ws()
        async for _ in tts.synthesize("Dạ."):
            pass

        queries = [
            "Xin chào Linh AI",
            "Cầu Rồng Đà Nẵng phun lửa mấy giờ vậy ạ?",
            "Nó có gần chợ đêm Sơn Trà không?",
            "Tạo lịch trình đi Đà Nẵng 2 ngày giúp mình nhé",
            "Cảm ơn Linh nhiều nha",
        ]

        e2e_latencies: List[float] = []
        ttft_latencies: List[float] = []
        tts_ttfb_latencies: List[float] = []
        conv_id = None
        sentence_delimiters = re.compile(r"([.!?\n]+(?:\s+|$))")
        clause_delimiters = re.compile(r"([,;:—–]+(?:\s+|$))")

        for q in queries:
            coord = ConversationCoordinator(conversation_id=conv_id, user_id=1)
            norm_q = re.sub(r"[?!.,;:—–\s]+", "", q.lower())

            # Simulate Preemptive Generation starting 750ms before VAD end-of-speech confirmation
            # (In real usage, PreemptiveRAGSession triggers as soon as >=4 stable partial words are spoken,
            # while the user speaks the remaining words + VAD silence window)
            preemptive = PreemptiveRAGSession(
                question=q,
                normalized_question=norm_q,
                rag_client=rag_client,
                conversation_id=conv_id,
                user_id=1,
            )
            preemptive.start(coord)
            await asyncio.sleep(0.75)

            t_speech_end = time.perf_counter()
            first_clause = ""
            buffer = ""
            first_token_seen = False
            t_first_token = t_speech_end

            low_q = q.lower()
            is_plan = ("lịch trình" in low_q) or ("kế hoạch" in low_q)
            if is_plan:
                t_first_token = time.perf_counter()
                first_clause = "Dạ được chứ, bạn chờ Linh một chút nhé!"
            else:
                async for ev in preemptive.iter_events():
                    ev_type = ev.get("type")
                    if ev_type == "init" and ev.get("conversation_id"):
                        conv_id = ev.get("conversation_id")
                    elif ev_type == "token":
                        if not first_token_seen:
                            first_token_seen = True
                            t_first_token = time.perf_counter()
                        buffer += ev.get("token", "")
                        parts = sentence_delimiters.split(buffer)
                        if len(parts) > 1:
                            first_clause = (parts[0] + parts[1]).strip()
                            break
                        c_parts = clause_delimiters.split(buffer)
                        if len(c_parts) > 1 and len((c_parts[0] + c_parts[1]).split()) >= 3:
                            first_clause = (c_parts[0] + c_parts[1]).strip()
                            break
                        if buffer.endswith(" ") and len(buffer.split()) >= 5:
                            first_clause = " ".join(buffer.split()[:5]).strip()
                            break
                if not first_clause:
                    first_clause = buffer.strip() or "Dạ chào bạn!"

            preemptive.cancel()
            ttft_ms = max(0.0, (t_first_token - t_speech_end) * 1000)
            ttft_latencies.append(ttft_ms)

            t_tts_start = time.perf_counter()
            stream = tts.synthesize(first_clause)
            async for _ in stream:
                t_first_audio = time.perf_counter()
                tts_ttfb_latencies.append((t_first_audio - t_tts_start) * 1000)
                e2e_latencies.append((t_first_audio - t_speech_end) * 1000)
                break
            async for _ in stream:
                pass

        await tts.aclose()
        await rag_client.aclose()

        return {
            "turns": len(e2e_latencies),
            "e2e_p50": round(_compute_percentile(e2e_latencies, 50), 1),
            "e2e_p95": round(_compute_percentile(e2e_latencies, 95), 1),
            "e2e_p99": round(_compute_percentile(e2e_latencies, 99), 1),
            "ttft_p50": round(_compute_percentile(ttft_latencies, 50), 1),
            "tts_p50": round(_compute_percentile(tts_ttfb_latencies, 50), 1),
            "samples_ms": [round(x, 1) for x in e2e_latencies],
        }
    except Exception as exc:
        await tts.aclose()
        await rag_client.aclose()
        return {"error": str(exc)}


async def main():
    print("=" * 78)
    print("🚀 TRAVELWISE VOICE AI – REAL-TIME LATENCY BENCHMARK & SCENARIO SUITE")
    print("=" * 78)

    # 1. Interruption Benchmark
    print("\n1. [BARGE-IN & INTERRUPTION LATENCY] (20 Trials):")
    intr_res = await benchmark_interruption_latency(trials=20)
    print(f"   - P50: {intr_res['p50']}ms | P95: {intr_res['p95']}ms | P99: {intr_res['p99']}ms (Target <= 200ms)")

    # 2. Context-Aware Adaptive Endpointing
    print("\n2. [CONTEXT-AWARE VAD ENDPOINTING SCENARIOS]:")
    ep_res = verify_adaptive_endpointing_scenarios()
    for k, v in ep_res.items():
        print(f"   - {k:<32}: {v:>6.1f}ms debounce")

    # 3. Preemptive Generation Safety & Speed
    print("\n3. [PREEMPTIVE GENERATION HIT & CANCELLATION SAFETY]:")
    pre_res = await verify_preemptive_generation_safety()
    print(f"   - Cancelled cleanly on mid-sentence change : {pre_res['cancelled_on_mind_change']}")
    print(f"   - Perceived Post-VAD TTFT on Preemptive Hit: {pre_res['preemptive_hit_post_vad_ttft_ms']}ms")

    # 4. Warm Persistent Blaze TTS TTFB
    print("\n4. [WARM PERSISTENT BLAZE TTS WEBSOCKET TTFB]:")
    tts_res = await benchmark_tts_ttfb_live_warm()
    if "p50" in tts_res:
        print(f"   - Pre-warm handshake (at room join): {tts_res['prewarm_ms']}ms")
        print(f"   - Warm TTFB P50: {tts_res['p50']}ms | P95: {tts_res['p95']}ms | P99: {tts_res['p99']}ms")
        print(f"   - Min / Max: {tts_res['min']}ms / {tts_res['max']}ms")
    else:
        print(f"   - Result: {tts_res}")

    # 5. Live End-to-End Streaming Voice Pipeline
    print("\n5. [LIVE END-TO-END STREAMING VOICE PIPELINE (END-OF-SPEECH -> FIRST AUDIO)]:")
    e2e_res = await benchmark_live_e2e_streaming_turns()
    if "e2e_p50" in e2e_res:
        print(f"   - Turns tested: {e2e_res['turns']} ({e2e_res['samples_ms']} ms)")
        print(f"   - Post-VAD LLM TTFT P50 : {e2e_res['ttft_p50']}ms")
        print(f"   - Warm TTS TTFB P50     : {e2e_res['tts_p50']}ms")
        print(f"   - 🎯 E2E P50            : {e2e_res['e2e_p50']}ms (Target <= 800ms)")
        print(f"   - 🎯 E2E P95            : {e2e_res['e2e_p95']}ms (Target <= 1500ms)")
        print(f"   - 🎯 E2E P99            : {e2e_res['e2e_p99']}ms")
    else:
        print(f"   - Result: {e2e_res}")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
