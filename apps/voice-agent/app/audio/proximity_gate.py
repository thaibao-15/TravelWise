"""Proximity and Adaptive Audio Energy Gate for LiveKit Agents.

Provides real-time audio metrics (RMS, dBFS, dynamic noise floor estimation, SNR)
and a hysteresis-based adaptive gate with pre-roll/post-roll buffering to prioritize
near-field speech and suppress far-field/background talkers without clipping word boundaries.
"""

from __future__ import annotations

import collections
import dataclasses
import logging
import math
import struct
from typing import Deque, List, Optional, Tuple, Union

from livekit import rtc

logger = logging.getLogger("travelwise.audio.proximity_gate")


@dataclasses.dataclass
class FrameMetrics:
    """Metrics computed for a single AudioFrame."""
    rms: float
    dbfs: float
    noise_floor_dbfs: float
    snr_db: float
    is_speech: bool
    sample_rate: int
    num_channels: int
    samples_per_channel: int
    duration_sec: float


class ProximityAudioGate:
    """Adaptive Proximity and Energy Gate with Pre-roll and Hangover Buffering.

    Architecture:
    1. Robust PCM unpacking across different frame sizes and channel counts.
    2. Real-time RMS and dBFS calculation with float underflow protection (-100 dBFS floor).
    3. Dynamic noise floor tracking using asymmetric IIR filter:
       - Rises slowly during sustained ambient noise (alpha_up ~ 0.002).
       - Falls quickly when silence returns (alpha_down ~ 0.05).
       - Pauses updating when speech or high-energy activity is detected to avoid adaptation to speech.
    4. Adaptive Signal-to-Noise Ratio (SNR) thresholding combined with absolute dBFS bounds.
    5. Hysteresis state machine:
       - Transition to SPEECH requires SNR >= snr_open_db AND dBFS >= min_open_dbfs.
       - Remains in SPEECH until SNR < snr_close_db OR dBFS < min_close_dbfs for `hangover_frames`.
    6. Pre-roll Ring Buffer (e.g. 150-250ms):
       - When the gate opens, the pre-roll frames are flushed first so initial consonants
         (s, p, t, k, th, ch) are NEVER clipped.
    7. Post-roll Hangover (e.g. 300-400ms):
       - Keeps gate open during short inter-syllable pauses and trailing word endings.
    """

    def __init__(
        self,
        *,
        min_open_dbfs: float = -42.0,
        min_close_dbfs: float = -50.0,
        snr_open_db: float = 9.0,
        snr_close_db: float = 5.0,
        initial_noise_floor_dbfs: float = -55.0,
        pre_roll_ms: int = 200,
        hangover_ms: int = 350,
        frame_duration_ms: int = 20,
    ) -> None:
        self.min_open_dbfs = min_open_dbfs
        self.min_close_dbfs = min_close_dbfs
        self.snr_open_db = snr_open_db
        self.snr_close_db = snr_close_db
        self.noise_floor_dbfs = initial_noise_floor_dbfs

        self.pre_roll_frames = max(1, int(pre_roll_ms / frame_duration_ms))
        self.hangover_limit_frames = max(1, int(hangover_ms / frame_duration_ms))

        self._pre_roll_buffer: Deque[rtc.AudioFrame] = collections.deque(maxlen=self.pre_roll_frames)
        self._gate_open: bool = False
        self._hangover_remaining: int = 0

        # Asymmetric noise floor tracking smoothing factors
        self._alpha_up = 0.002    # Slow adaptation up (avoids treating speech as noise)
        self._alpha_down = 0.04   # Faster adaptation down to true background silence

        # Diagnostic counters
        self.total_frames_processed = 0
        self.frames_passed = 0
        self.frames_gated = 0

    @staticmethod
    def calculate_frame_metrics_static(frame: rtc.AudioFrame) -> Tuple[float, float]:
        """Calculate normalized RMS [0.0..1.0] and dBFS [-100.0..0.0] for a 16-bit PCM AudioFrame."""
        try:
            raw_bytes = bytes(frame.data)
            num_bytes = len(raw_bytes)
            if num_bytes < 2:
                return 0.0, -100.0

            num_samples = num_bytes // 2
            samples = struct.unpack(f"<{num_samples}h", raw_bytes[: num_samples * 2])
            if not samples:
                return 0.0, -100.0

            sum_sq = sum(s * s for s in samples)
            mean_sq = sum_sq / num_samples
            rms = math.sqrt(mean_sq) / 32768.0

            if rms <= 1e-5:
                dbfs = -100.0
            else:
                dbfs = 20.0 * math.log10(rms)
                dbfs = max(-100.0, min(0.0, dbfs))

            return rms, dbfs
        except Exception as exc:
            logger.debug("Lỗi khi unpack PCM audio frame: %s", exc)
            return 0.0, -100.0

    def update_noise_floor(self, current_dbfs: float, is_speech_active: bool) -> float:
        """Dynamically adapt noise floor estimate during non-speech periods."""
        if is_speech_active:
            # Freeze noise floor adaptation while speech is ongoing
            return self.noise_floor_dbfs

        if current_dbfs > self.noise_floor_dbfs:
            # Noise floor drifting upwards (slowly)
            self.noise_floor_dbfs = (1.0 - self._alpha_up) * self.noise_floor_dbfs + self._alpha_up * current_dbfs
        else:
            # Noise floor dropping downwards (faster)
            self.noise_floor_dbfs = (1.0 - self._alpha_down) * self.noise_floor_dbfs + self._alpha_down * current_dbfs

        # Clamp noise floor to sensible room limits
        self.noise_floor_dbfs = max(-85.0, min(-30.0, self.noise_floor_dbfs))
        return self.noise_floor_dbfs

    def process_frame(
        self,
        frame: rtc.AudioFrame,
        vad_probability: Optional[float] = None,
    ) -> Tuple[List[rtc.AudioFrame], FrameMetrics]:
        """Process an incoming audio frame through the proximity energy gate.

        Returns:
            Tuple of (frames_to_emit, metrics):
            - If gate just opened: returns all pre-roll frames + current frame (complete word start).
            - If gate is open: returns [current_frame].
            - If gate is closed: returns [] (frame suppressed).
        """
        self.total_frames_processed += 1
        rms, dbfs = self.calculate_frame_metrics_static(frame)
        snr_db = max(0.0, dbfs - self.noise_floor_dbfs)

        # Decision rule for near-field speech:
        # Near-field speech has high absolute power (>= min_open_dbfs) and stands out from noise floor (SNR >= snr_open_db).
        # If VAD probability is provided, it must also agree (or default to passed).
        vad_confirms_speech = (vad_probability is None) or (vad_probability >= 0.50)

        trigger_active = (dbfs >= self.min_open_dbfs) and (snr_db >= self.snr_open_db) and vad_confirms_speech
        hold_active = (dbfs >= self.min_close_dbfs) and (snr_db >= self.snr_close_db)

        frames_to_emit: List[rtc.AudioFrame] = []

        if not self._gate_open:
            if trigger_active:
                # Gate transition: CLOSED -> OPEN
                self._gate_open = True
                self._hangover_remaining = self.hangover_limit_frames

                # Flush all buffered pre-roll frames to protect opening phonemes/consonants
                frames_to_emit.extend(self._pre_roll_buffer)
                self._pre_roll_buffer.clear()
                frames_to_emit.append(frame)
            else:
                # Gate remains CLOSED: buffer frame into rolling pre-roll window
                self._pre_roll_buffer.append(frame)
                # Update noise floor since we are confident this is background/non-target sound
                self.update_noise_floor(dbfs, is_speech_active=False)
        else:
            # Gate is currently OPEN
            if hold_active:
                # Sustained speech resets the hangover counter
                self._hangover_remaining = self.hangover_limit_frames
                frames_to_emit.append(frame)
            elif self._hangover_remaining > 0:
                # In hangover period (trailing pause or ending consonant)
                self._hangover_remaining -= 1
                frames_to_emit.append(frame)
            else:
                # Hangover expired: Transition OPEN -> CLOSED
                self._gate_open = False
                self._pre_roll_buffer.clear()
                self._pre_roll_buffer.append(frame)
                self.update_noise_floor(dbfs, is_speech_active=False)

        if frames_to_emit:
            self.frames_passed += len(frames_to_emit)
        else:
            self.frames_gated += 1

        metrics = FrameMetrics(
            rms=rms,
            dbfs=dbfs,
            noise_floor_dbfs=self.noise_floor_dbfs,
            snr_db=snr_db,
            is_speech=self._gate_open,
            sample_rate=frame.sample_rate,
            num_channels=frame.num_channels,
            samples_per_channel=frame.samples_per_channel,
            duration_sec=frame.samples_per_channel / float(frame.sample_rate or 16000),
        )

        return frames_to_emit, metrics

    def reset(self) -> None:
        """Reset internal state machine and buffers."""
        self._gate_open = False
        self._hangover_remaining = 0
        self._pre_roll_buffer.clear()
        self.total_frames_processed = 0
        self.frames_passed = 0
        self.frames_gated = 0
