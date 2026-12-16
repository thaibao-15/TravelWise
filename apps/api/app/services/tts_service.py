import time
import httpx
import asyncio
import hashlib
import json
import logging
import re
from typing import AsyncGenerator, Optional

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.core.config import settings

logger = logging.getLogger(__name__)


class BlazeTTSError(Exception):
    """Base exception for Blaze TTS operations."""

    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _PersistentWSHandle:
    """Holds a reusable authenticated Blaze TTS WebSocket and a synthesis lock per event loop."""

    def __init__(self) -> None:
        self.ws: Optional[websockets.ClientConnection] = None
        self.lock: asyncio.Lock = asyncio.Lock()


def _is_ws_alive(ws: Optional[websockets.ClientConnection]) -> bool:
    if ws is None:
        return False
    if getattr(ws, "closed", False) is True:
        return False
    state = getattr(ws, "state", None)
    if isinstance(state, int) and state != 1:
        return False
    if getattr(ws, "close_code", None) is not None:
        return False
    return True


class BlazeTTSService:
    """Service to handle Realtime Text-to-Speech synthesis with Blaze AI via persistent WebSocket."""

    _audio_cache: dict[str, bytes] = {}
    _inflight_futures: dict[str, asyncio.Future] = {}
    _voices_cache: Optional[list[dict]] = None
    _voices_cache_time: float = 0.0
    _ws_pool: dict[tuple[str, str, int], _PersistentWSHandle] = {}

    def __init__(
        self,
        api_key: Optional[str] = None,
        ws_url: Optional[str] = None,
        speaker_id: Optional[str] = None,
        model: Optional[str] = None,
        speed: Optional[str] = None,
        audio_format: Optional[str] = None,
        audio_quality: Optional[int] = None,
        normalization: Optional[str] = None,
        language: Optional[str] = None,
    ):
        self.api_key = api_key if api_key is not None else settings.BLAZE_API_KEY
        self.ws_url = ws_url or getattr(settings, "BLAZE_TTS_WS_URL", "wss://api.blaze.vn/v1/tts/realtime")
        self.speaker_id = speaker_id or settings.BLAZE_TTS_SPEAKER_ID
        self.model = model or settings.BLAZE_TTS_MODEL
        self.speed = speed or settings.BLAZE_TTS_SPEED
        self.audio_format = audio_format or settings.BLAZE_TTS_AUDIO_FORMAT
        self.audio_quality = audio_quality or settings.BLAZE_TTS_AUDIO_QUALITY
        self.normalization = normalization or settings.BLAZE_TTS_NORMALIZATION
        self.language = language or "vi"

    def validate_configuration(self) -> None:
        """Ensure necessary configuration exists."""
        if not self.api_key or not self.api_key.strip():
            raise BlazeTTSError(
                "BLAZE_API_KEY chưa được cấu hình trong .env. Vui lòng thêm BLAZE_API_KEY để sử dụng tính năng TTS.",
                status_code=401,
            )

    @staticmethod
    def clean_text(text: str) -> str:
        """Clean markdown symbols, bullets, links and code blocks for smooth natural speech."""
        cleaned = re.sub(r"```[\s\S]*?```", "", text)
        cleaned = re.sub(r"`.*?`", "", cleaned)
        cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
        cleaned = re.sub(r"[*_~#>-]", " ", cleaned)
        cleaned = re.sub(r"https?://\S+", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    async def stream_speech(self, text: str) -> AsyncGenerator[bytes, None]:
        """Stream synthesized audio chunks in real-time from Blaze WebSocket API with full pipelining."""
        self.validate_configuration()

        cleaned_text = self.clean_text(text)
        if not cleaned_text:
            raise BlazeTTSError("Nội dung văn bản để đọc không được để trống.", status_code=400)

        cache_key = hashlib.sha256(
            f"{cleaned_text}:{self.speaker_id}:{self.model}:{self.speed}:{self.audio_format}".encode("utf-8")
        ).hexdigest()

        # 1. Fast in-memory cache hit (0ms)
        if cache_key in self._audio_cache:
            cached_audio = self._audio_cache[cache_key]
            chunk_size = 16384
            for i in range(0, len(cached_audio), chunk_size):
                yield cached_audio[i : i + chunk_size]
            return

        # 2. In-flight coalescing: If another request for the same text is in progress, wait for it
        if cache_key in self._inflight_futures:
            logger.info("Coalescing concurrent TTS request for key %s", cache_key[:8])
            try:
                full_audio = await asyncio.shield(self._inflight_futures[cache_key])
                chunk_size = 16384
                for i in range(0, len(full_audio), chunk_size):
                    yield full_audio[i : i + chunk_size]
                return
            except Exception:
                # If the in-flight one failed, continue to do our own fetch
                pass

        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._inflight_futures[cache_key] = future

        query_payload = {
            "query": cleaned_text,
            "language": self.language,
            "audio_format": self.audio_format,
            "audio_quality": self.audio_quality,
            "audio_speed": str(self.speed),
            "speaker_id": self.speaker_id,
            "normalization": self.normalization,
            "model": self.model,
        }

        if not self.api_key:
            raise BlazeTTSError(
                "BLAZE_API_KEY chưa được cấu hình trong .env. Vui lòng thêm BLAZE_API_KEY để sử dụng tính năng TTS.",
                status_code=401,
            )
        api_key_clean = self.api_key.strip()

        auth_payload = {
            "token": api_key_clean,
            "strategy": "request",
        }

        pool_key = (self.ws_url, api_key_clean, id(loop))
        handle = self._ws_pool.get(pool_key)
        if handle is None:
            handle = _PersistentWSHandle()
            self._ws_pool[pool_key] = handle

        collected_chunks: list[bytes] = []

        try:
            async with handle.lock:
                for attempt in range(2):
                    collected_chunks.clear()
                    try:
                        ws = handle.ws
                        if not _is_ws_alive(ws):
                            connect_coro = websockets.connect(
                                self.ws_url,
                                ping_interval=20,
                                ping_timeout=20,
                                max_size=10 * 1024 * 1024,
                                compression=None,
                            )
                            if hasattr(connect_coro, "__aenter__"):
                                ws = await connect_coro.__aenter__()
                            else:
                                ws = await connect_coro
                            await ws.send(json.dumps(auth_payload))
                            handle.ws = ws

                        if ws is None:
                            raise BlazeTTSError(
                                "Không thể thiết lập kết nối WebSocket tới Blaze TTS.",
                                status_code=502,
                            )

                        await ws.send(json.dumps(query_payload))

                        while True:
                            frame = await asyncio.wait_for(ws.recv(), timeout=20.0)
                            if isinstance(frame, bytes):
                                collected_chunks.append(frame)
                                yield frame
                                continue

                            data = json.loads(frame)
                            event = data.get("type") or data.get("status")
                            if event == "finished-byte-stream":
                                break
                            if event in ("failed-request", "internal-error", "error"):
                                err_msg = data.get("message", "Lỗi tạo giọng đọc từ máy chủ Blaze AI.")
                                logger.error("Blaze TTS stream error: %s", data)
                                raise BlazeTTSError(err_msg, status_code=502)
                        break

                    except (ConnectionClosed, WebSocketException) as ws_err:
                        if handle.ws is not None:
                            try:
                                await handle.ws.close()
                            except Exception:
                                pass
                            handle.ws = None
                        if attempt == 0 and not collected_chunks:
                            logger.debug("Reconnecting persistent Blaze TTS WebSocket after disconnect: %s", ws_err)
                            continue
                        raise

            full_audio = b"".join(collected_chunks)
            if full_audio:
                # Limit cache size to 200 items
                if len(self._audio_cache) > 200:
                    self._audio_cache.pop(next(iter(self._audio_cache)))
                self._audio_cache[cache_key] = full_audio
                if not future.done():
                    future.set_result(full_audio)

        except asyncio.CancelledError:
            # Close persistent socket on stream cancellation so unread audio bytes never leak into next request
            if handle.ws is not None:
                try:
                    await handle.ws.close()
                except Exception:
                    pass
                handle.ws = None
            if not future.done():
                future.cancel()
            raise
        except ConnectionClosed as e:
            logger.error("Blaze TTS WebSocket connection closed: %s", e)
            if not collected_chunks:
                if not future.done():
                    future.set_exception(e)
                raise BlazeTTSError("Mất kết nối với máy chủ Blaze TTS Realtime.", status_code=502)
        except WebSocketException as e:
            logger.error("Blaze TTS WebSocket error: %s", e)
            if not collected_chunks:
                if not future.done():
                    future.set_exception(e)
                raise BlazeTTSError(f"Lỗi WebSocket Blaze TTS: {str(e)}", status_code=502)
        except asyncio.TimeoutError as e:
            logger.error("Blaze TTS WebSocket timed out.")
            if handle.ws is not None:
                try:
                    await handle.ws.close()
                except Exception:
                    pass
                handle.ws = None
            if not collected_chunks:
                if not future.done():
                    future.set_exception(e)
                raise BlazeTTSError("Quá thời gian chờ phản hồi từ Blaze TTS Realtime.", status_code=504)
        finally:
            self._inflight_futures.pop(cache_key, None)

    async def synthesize_speech(self, text: str) -> bytes:
        """Synthesize text into complete audio bytes (MP3) using Realtime WebSocket stream."""
        chunks: list[bytes] = []
        async for chunk in self.stream_speech(text):
            chunks.append(chunk)

        full_audio = b"".join(chunks)
        if not full_audio:
            raise BlazeTTSError("Không nhận được dữ liệu âm thanh từ Blaze TTS.", status_code=502)
        return full_audio

    @classmethod
    async def get_voices(
        cls,
        api_key: Optional[str] = None,
        voices_url: Optional[str] = None,
        language: Optional[str] = None,
        gender: Optional[str] = None,
        province: Optional[str] = None,
        force_refresh: bool = False,
    ) -> list[dict]:
        """Fetch all available Text-to-Speech voices from Blaze AI."""
        key = api_key if api_key is not None else settings.BLAZE_API_KEY
        if not key or not key.strip():
            raise BlazeTTSError(
                "BLAZE_API_KEY chưa được cấu hình trong .env. Vui lòng thêm BLAZE_API_KEY để lấy danh sách giọng nói.",
                status_code=401,
            )

        url = voices_url or getattr(settings, "BLAZE_TTS_VOICES_URL", "https://api.blaze.vn/v1/audio/voices")
        now = time.time()

        if not force_refresh and cls._voices_cache is not None and (now - cls._voices_cache_time < 3600):
            voices = cls._voices_cache
        else:
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    headers = {
                        "Authorization": f"Bearer {key.strip()}",
                        "Accept": "application/json",
                    }
                    response = await client.get(url, headers=headers)
                    if response.status_code == 401:
                        raise BlazeTTSError("API Key không hợp lệ hoặc hết hạn khi gọi Blaze Voices API.", status_code=401)
                    if response.status_code != 200:
                        raise BlazeTTSError(
                            f"Lỗi từ máy chủ Blaze Voices ({response.status_code}): {response.text[:200]}",
                            status_code=502,
                        )
                    data = response.json()
                    if not isinstance(data, list):
                        raise BlazeTTSError("Dữ liệu danh sách giọng nói từ Blaze AI không hợp lệ.", status_code=502)
                    cls._voices_cache = data
                    cls._voices_cache_time = now
                    voices = data
            except httpx.TimeoutException:
                raise BlazeTTSError("Hết thời gian chờ kết nối đến máy chủ Blaze AI Voices.", status_code=504)
            except httpx.RequestError as exc:
                raise BlazeTTSError(f"Lỗi kết nối đến máy chủ Blaze AI Voices: {exc}", status_code=502)

        filtered = voices
        if language:
            lang_lower = language.lower()
            filtered = [v for v in filtered if (v.get("language") or "").lower() == lang_lower]
        if gender:
            gender_lower = gender.lower()
            filtered = [v for v in filtered if (v.get("gender") or "").lower() == gender_lower]
        if province:
            prov_lower = province.lower()
            filtered = [v for v in filtered if prov_lower in (v.get("province") or "").lower()]

        return filtered
