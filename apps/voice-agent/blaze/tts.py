"""Blaze AI Text-To-Speech (TTS) Adapter for LiveKit Agents."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

import websockets
from websockets.exceptions import ConnectionClosed, InvalidStatus

from livekit.agents import (
    DEFAULT_API_CONNECT_OPTIONS,
    APIConnectOptions,
    tts,
    utils,
)

try:
    from config import config
except ImportError:
    from ..config import config
from .exceptions import (
    BlazeAuthError,
    BlazeConnectionError,
    BlazeTTSError,
    BlazeTimeoutError,
)

logger = logging.getLogger("travelwise.blaze.tts")


def _is_ws_open(ws: Any) -> bool:
    """Check whether a websockets connection (v10-v17+ or test mock) is open."""
    if ws is None:
        return False
    if getattr(ws, "closed", False) is True:
        return False
    state = getattr(ws, "state", None)
    if isinstance(state, int) and state != 1:  # websockets.protocol.State.OPEN == 1
        return False
    close_code = getattr(ws, "close_code", None)
    if isinstance(close_code, int):
        return False
    return True


class BlazeTTS(tts.TTS):
    """Blaze AI Realtime TTS provider plugin for LiveKit Agents.

    Connects to Blaze AI's WebSocket TTS service (wss://api.blaze.vn/v1/tts/realtime)
    with persistent WebSocket connection reuse, pipelined query synthesis, MP3 streaming,
    and native livekit AudioStreamDecoder.
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        ws_url: Optional[str] = None,
        speaker_id: Optional[str] = None,
        model: Optional[str] = None,
        speed: Optional[str] = None,
        audio_quality: Optional[int] = None,
        audio_format: Optional[str] = None,
        normalization: Optional[str] = None,
        sample_rate: int = 24000,
        num_channels: int = 1,
    ) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(
                streaming=False,
                aligned_transcript=False,
            ),
            sample_rate=sample_rate,
            num_channels=num_channels,
        )
        self._api_key = api_key.strip() if api_key is not None else config.BLAZE_API_KEY.strip()
        self._ws_url = ws_url.strip() if ws_url is not None else config.BLAZE_TTS_WS_URL.strip()
        self._speaker_id = speaker_id.strip() if speaker_id is not None else config.BLAZE_TTS_SPEAKER_ID.strip()
        self._model = model.strip() if model is not None else config.BLAZE_TTS_MODEL.strip()
        self._speed = speed.strip() if speed is not None else config.BLAZE_TTS_SPEED.strip()
        self._audio_quality = audio_quality if audio_quality is not None else config.BLAZE_TTS_AUDIO_QUALITY
        self._audio_format = audio_format.strip() if audio_format is not None else config.BLAZE_TTS_AUDIO_FORMAT.strip()
        self._normalization = normalization.strip() if normalization is not None else config.BLAZE_TTS_NORMALIZATION.strip()

        # Persistent WebSocket connection state
        self._ws: Any = None
        self._conn_lock: asyncio.Lock = asyncio.Lock()
        self._synth_lock: asyncio.Lock = asyncio.Lock()

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider(self) -> str:
        return "blaze"

    @property
    def speaker_id(self) -> str:
        return self._speaker_id

    @property
    def speed(self) -> str:
        return self._speed

    @property
    def audio_quality(self) -> int:
        return self._audio_quality

    @property
    def audio_format(self) -> str:
        return self._audio_format

    @property
    def normalization(self) -> str:
        return self._normalization

    @property
    def api_key(self) -> str:
        return self._api_key

    @property
    def ws_url(self) -> str:
        return self._ws_url

    def update_voice_settings(
        self,
        *,
        speaker_id: Optional[str] = None,
        speed: Optional[str] = None,
    ) -> None:
        """Update the voice used for future synthesis requests."""
        if speaker_id is not None:
            clean_speaker_id = speaker_id.strip()
            if not clean_speaker_id or len(clean_speaker_id) > 100 or not all(
                char.isalnum() or char in "-_" for char in clean_speaker_id
            ):
                raise ValueError("Invalid TTS speaker ID.")
            self._speaker_id = clean_speaker_id

        if speed is not None:
            clean_speed = speed.strip()
            if clean_speed not in {"1.0", "1.2", "1.5"}:
                raise ValueError("Unsupported TTS speed.")
            self._speed = clean_speed

    async def get_or_connect_ws(
        self,
        connect_timeout: float = 10.0,
    ) -> Any:
        """Get or establish an active, authenticated persistent WebSocket connection."""
        if not self._api_key:
            raise BlazeAuthError("BLAZE_API_KEY chưa được cấu hình cho Blaze AI TTS.")

        async with self._conn_lock:
            # Check if existing connection is still alive
            if self._ws is not None and _is_ws_open(self._ws):
                return self._ws

            ws_url = self._ws_url or "wss://api.blaze.vn/v1/tts/realtime"
            logger.debug(
                "Đang mở kết nối Persistent WebSocket tới Blaze TTS: %s (speaker=%s, model=%s)",
                ws_url,
                self._speaker_id,
                self._model,
            )

            try:
                connect_coro = websockets.connect(
                    ws_url,
                    open_timeout=connect_timeout,
                    max_size=10 * 1024 * 1024,
                    ping_interval=20,
                    ping_timeout=20,
                    compression=None,
                )
                # Handle both direct async call (normal runtime) and async context manager (mocked unit tests)
                if hasattr(connect_coro, "__aenter__"):
                    ws = await connect_coro.__aenter__()
                else:
                    ws = await connect_coro

                # Send authentication frame immediately after connect
                auth_msg = {
                    "token": self._api_key,
                    "strategy": "request",
                }
                await ws.send(json.dumps(auth_msg))
                self._ws = ws
                logger.info("✅ Kết nối Persistent WebSocket Blaze TTS thành công và đã xác thực.")
                return self._ws

            except InvalidStatus as exc:
                response = getattr(exc, "response", None)
                status = getattr(response, "status_code", getattr(exc, "status_code", -1))
                if status in (401, 403):
                    raise BlazeAuthError(f"Blaze API Key không hợp lệ hoặc bị từ chối (HTTP {status}).") from exc
                raise BlazeConnectionError(f"Máy chủ Blaze TTS trả về mã lỗi HTTP {status}.") from exc
            except ConnectionClosed as exc:
                raise BlazeConnectionError(f"Mất kết nối với Blaze TTS (code: {exc.code}, reason: {exc.reason})") from exc
            except (BlazeAuthError, BlazeConnectionError):
                raise
            except Exception as exc:
                logger.error("Lỗi khi kết nối Persistent WebSocket Blaze TTS: %s", exc)
                raise BlazeConnectionError(f"Không thể kết nối đến Blaze TTS: {exc}") from exc

    async def aclose(self) -> None:
        """Gracefully close the persistent WebSocket connection."""
        async with self._conn_lock:
            if self._ws is not None:
                try:
                    await self._ws.close()
                except Exception as exc:
                    logger.debug("Lỗi khi đóng WebSocket Blaze TTS: %s", exc)
                finally:
                    self._ws = None
                    logger.info("Đã đóng kết nối Persistent WebSocket Blaze TTS.")

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> BlazeChunkedStream:
        """Synthesize text into speech using Blaze AI Realtime WebSocket API."""
        return BlazeChunkedStream(
            tts=self,
            input_text=text,
            conn_options=conn_options,
        )


class BlazeChunkedStream(tts.ChunkedStream):
    """Audio stream executing real-time speech synthesis against Blaze TTS."""

    def __init__(
        self,
        *,
        tts: BlazeTTS,
        input_text: str,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> None:
        super().__init__(
            tts=tts,
            input_text=input_text,
            conn_options=conn_options,
        )
        self._blaze_tts: BlazeTTS = tts

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        """Execute query synthesis on persistent WebSocket session and stream MP3 chunks."""
        clean_text = self._input_text.strip()
        if not clean_text:
            return

        if not self._blaze_tts.api_key:
            raise BlazeAuthError("BLAZE_API_KEY chưa được cấu hình cho Blaze AI TTS.")

        req_id = utils.shortuuid()
        output_emitter.initialize(
            request_id=req_id,
            sample_rate=self._blaze_tts.sample_rate,
            num_channels=self._blaze_tts.num_channels,
            mime_type=f"audio/{self._blaze_tts.audio_format}",
            stream=False,
        )

        connect_timeout = self._conn_options.timeout or 10.0

        query_msg = {
            "query": clean_text,
            "language": "vi",
            "audio_format": self._blaze_tts.audio_format,
            "audio_quality": self._blaze_tts.audio_quality,
            "audio_speed": str(self._blaze_tts.speed),
            "speaker_id": self._blaze_tts.speaker_id,
            "normalization": self._blaze_tts.normalization,
            "model": self._blaze_tts.model,
        }

        # Use _synth_lock so multiple sentences pipeline safely over the persistent connection
        async with self._blaze_tts._synth_lock:
            for attempt in range(2):
                ws = await self._blaze_tts.get_or_connect_ws(connect_timeout=connect_timeout)
                try:
                    await ws.send(json.dumps(query_msg))

                    bytes_received = 0
                    while True:
                        try:
                            raw_msg = await asyncio.wait_for(ws.recv(), timeout=connect_timeout)
                        except asyncio.TimeoutError as exc:
                            raise BlazeTimeoutError("Quá thời gian chờ phản hồi âm thanh từ Blaze TTS.") from exc

                        if isinstance(raw_msg, bytes):
                            bytes_received += len(raw_msg)
                            output_emitter.push(raw_msg)
                        elif isinstance(raw_msg, str):
                            try:
                                data = json.loads(raw_msg)
                            except Exception:
                                continue

                            event = data.get("type") or data.get("status")
                            if event == "finished-byte-stream":
                                logger.debug(
                                    "Blaze TTS stream hoàn tất. Tổng dung lượng: %d bytes (text: '%s...')",
                                    bytes_received,
                                    clean_text[:30],
                                )
                                return
                            elif event in ("failed-request", "internal-error", "error"):
                                err_msg = data.get("message") or "Lỗi từ dịch vụ tạo giọng đọc Blaze AI TTS."
                                raise BlazeTTSError(err_msg)

                except (ConnectionClosed, websockets.WebSocketException) as ws_err:
                    logger.warning("Mất kết nối WebSocket Blaze TTS trong khi nhận dữ liệu (attempt=%d): %s", attempt, ws_err)
                    await self._blaze_tts.aclose()
                    if attempt == 1:
                        raise BlazeConnectionError(f"Mất kết nối với Blaze TTS sau khi thử lại: {ws_err}") from ws_err
                except (BlazeAuthError, BlazeTTSError):
                    raise
                except BlazeTimeoutError:
                    await self._blaze_tts.aclose()
                    raise
                except asyncio.CancelledError:
                    logger.debug("Blaze TTS synthesize cancelled; closing WebSocket to flush unread audio chunks.")
                    await self._blaze_tts.aclose()
                    raise
                except Exception as exc:
                    logger.error("Lỗi không xác định trong Blaze TTS stream: %s", exc, exc_info=True)
                    await self._blaze_tts.aclose()
                    if attempt == 1:
                        raise BlazeTTSError(f"Lỗi phiên TTS Blaze AI: {str(exc)}") from exc
