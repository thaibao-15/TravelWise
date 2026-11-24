"""Comprehensive Unit Tests for Proximity Audio Gate."""

import math
import struct
import unittest

from livekit import rtc

from app.audio.proximity_gate import FrameMetrics, ProximityAudioGate


def generate_frame(
    amplitude: float,
    frequency: float = 440.0,
    sample_rate: int = 16000,
    duration_ms: int = 20,
) -> rtc.AudioFrame:
    """Generate synthetic PCM 16-bit audio frame."""
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    pcm_bytes = bytearray()
    for i in range(num_samples):
        val = int(amplitude * 32767 * math.sin(2 * math.pi * frequency * i / sample_rate))
        pcm_bytes.extend(struct.pack("<h", val))

    return rtc.AudioFrame(
        data=bytes(pcm_bytes),
        sample_rate=sample_rate,
        num_channels=1,
        samples_per_channel=num_samples,
    )


class TestProximityAudioGate(unittest.TestCase):
    def setUp(self):
        self.gate = ProximityAudioGate(
            min_open_dbfs=-42.0,
            min_close_dbfs=-50.0,
            snr_open_db=8.0,
            snr_close_db=4.0,
            initial_noise_floor_dbfs=-55.0,
            pre_roll_ms=60,   # 3 frames of 20ms
            hangover_ms=60,   # 3 frames of 20ms
            frame_duration_ms=20,
        )

    def test_rms_and_dbfs_calculation(self):
        # 1. Pure silence
        silent_frame = rtc.AudioFrame.create(16000, 1, 320)
        rms, dbfs = ProximityAudioGate.calculate_frame_metrics_static(silent_frame)
        self.assertEqual(rms, 0.0)
        self.assertEqual(dbfs, -100.0)

        # 2. Near full-scale sine wave (amp = 0.9)
        loud_frame = generate_frame(amplitude=0.9)
        rms_loud, dbfs_loud = ProximityAudioGate.calculate_frame_metrics_static(loud_frame)
        self.assertGreater(rms_loud, 0.5)
        self.assertGreater(dbfs_loud, -10.0)

        # 3. Far-field / faint whisper (amp = 0.005)
        faint_frame = generate_frame(amplitude=0.005)
        rms_faint, dbfs_faint = ProximityAudioGate.calculate_frame_metrics_static(faint_frame)
        self.assertLess(rms_faint, 0.005)
        self.assertLess(dbfs_faint, -45.0)

    def test_noise_floor_adaptation(self):
        gate = ProximityAudioGate(initial_noise_floor_dbfs=-60.0)
        # Background frames around -50 dBFS should gradually adapt noise floor upwards
        for _ in range(50):
            gate.update_noise_floor(current_dbfs=-50.0, is_speech_active=False)

        self.assertGreater(gate.noise_floor_dbfs, -60.0)
        self.assertLessEqual(gate.noise_floor_dbfs, -50.0)

        # In speech mode, noise floor should FREEZE
        frozen_level = gate.noise_floor_dbfs
        gate.update_noise_floor(current_dbfs=-20.0, is_speech_active=True)
        self.assertEqual(gate.noise_floor_dbfs, frozen_level)

    def test_pre_roll_buffer_preserves_initial_phonemes(self):
        # Feed 3 silence/noise frames (these will enter pre-roll buffer)
        faint_frame1 = generate_frame(amplitude=0.002)
        faint_frame2 = generate_frame(amplitude=0.003)
        faint_frame3 = generate_frame(amplitude=0.002)

        out1, _ = self.gate.process_frame(faint_frame1)
        out2, _ = self.gate.process_frame(faint_frame2)
        out3, _ = self.gate.process_frame(faint_frame3)

        self.assertEqual(len(out1), 0)
        self.assertEqual(len(out2), 0)
        self.assertEqual(len(out3), 0)

        # Now feed a speech frame that opens the gate
        speech_frame = generate_frame(amplitude=0.1)  # Loud near-field speech (~ -23 dBFS)
        out_speech, metrics = self.gate.process_frame(speech_frame)

        # Gate opened: must return buffered pre-roll frames + current speech frame!
        self.assertTrue(metrics.is_speech)
        self.assertGreaterEqual(len(out_speech), 2)  # pre-roll + speech frame

    def test_hangover_prevents_premature_close(self):
        speech_frame = generate_frame(amplitude=0.1)
        self.gate.process_frame(speech_frame)  # Gate opens

        # Sudden quiet frame (like a stop consonant or breath between words)
        quiet_frame = generate_frame(amplitude=0.001)
        out_hangover, metrics = self.gate.process_frame(quiet_frame)

        # Hangover should keep gate open and emit the quiet frame without clipping
        self.assertEqual(len(out_hangover), 1)
        self.assertTrue(metrics.is_speech)

    def test_short_utterances_pass(self):
        # Short phrase like 'Có' or 'Đi thôi' (~ 3 frames of speech)
        speech_frame = generate_frame(amplitude=0.08)

        emitted_total = 0
        for _ in range(3):
            frames, _ = self.gate.process_frame(speech_frame)
            emitted_total += len(frames)

        self.assertGreaterEqual(emitted_total, 3)


if __name__ == "__main__":
    unittest.main()
