"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AudioLines,
  Mic,
  Pause,
  Play,
  Radio,
  RefreshCw,
  Sliders,
  Volume2,
} from "lucide-react";
import { adminService } from "@/services/admin.service";
import type { BlazeVoiceItem, LiveKitStatus, STTStatus, TTSStatus } from "@/types/admin";
import {
  AdminPageHeader,
  DataSlotNotice,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

interface EmotionPreset {
  id: string;
  label: string;
  tag: string;
  cadenceNote: string;
  sampleLine: string;
}

const EMOTION_PRESETS: EmotionPreset[] = [
  {
    id: "happy",
    label: "Happy",
    tag: "Tươi tắn",
    cadenceNote: "Âm sắc sáng, nhịp tự nhiên khi chào đón khách.",
    sampleLine: "Xin chào! Rất vui được đồng hành cùng bạn trong chuyến khám phá Đà Nẵng hôm nay.",
  },
  {
    id: "excited",
    label: "Excited",
    tag: "Hào hứng",
    cadenceNote: "Nhấn mạnh điểm đặc sắc và lời mời tham gia quiz.",
    sampleLine: "Tuyệt vời! Bạn vừa trả lời chính xác rồi, mình sang thử thách tiếp theo tại Hội An nhé!",
  },
  {
    id: "curious",
    label: "Curious",
    tag: "Gợi mở",
    cadenceNote: "Ngữ điệu hỏi tự nhiên, giữ khoảng dừng chờ người dùng.",
    sampleLine: "Theo bạn, Cầu Rồng ở Đà Nẵng thường phun lửa và phun nước vào lúc mấy giờ cuối tuần?",
  },
  {
    id: "friendly",
    label: "Friendly",
    tag: "Thân thiện",
    cadenceNote: "Giọng ấm, tốc độ vừa phải cho đối thoại rảnh tay.",
    sampleLine: "Nếu bạn thích không khí yên bình, buổi sáng sớm dạo quanh Hồ Xuân Hương rất dễ chịu đó.",
  },
  {
    id: "calm",
    label: "Calm",
    tag: "Điềm tĩnh",
    cadenceNote: "Nhịp chậm rãi hơn cho thuyết minh di tích lịch sử.",
    sampleLine: "Đại Nội Huế lưu giữ nhiều dấu ấn kiến trúc cung đình triều Nguyễn qua hàng trăm năm.",
  },
  {
    id: "empathetic",
    label: "Empathetic",
    tag: "Thấu cảm",
    cadenceNote: "Nhẹ nhàng khi khuyến khích người dùng thử lại hoặc gợi ý.",
    sampleLine: "Không sao đâu, bạn cứ suy nghĩ thêm nhé. Mình gợi ý nhỏ là khung giờ tối sau bữa ăn đấy.",
  },
];

const CONVERSATION_STYLES = [
  {
    id: "playful",
    name: "Playful Companion",
    speed: "1.05",
    description: "Đồng hành vui vẻ, tung hứng quiz ngắn và dừng lắng nghe rảnh tay.",
  },
  {
    id: "editorial",
    name: "Editorial Guide",
    speed: "0.95",
    description: "Thuyết minh văn hóa - lịch sử chắt lọc, ngắt nghỉ rõ ràng.",
  },
  {
    id: "concierge",
    name: "Calm Concierge",
    speed: "1.0",
    description: "Điều phối lịch trình chính xác về giờ mở cửa, đường đi và thời tiết.",
  },
];

export default function AdminVoiceAIPage() {
  const [livekit, setLivekit] = useState<LiveKitStatus | null>(null);
  const [tts, setTts] = useState<TTSStatus | null>(null);
  const [stt, setStt] = useState<STTStatus | null>(null);
  const [voices, setVoices] = useState<BlazeVoiceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Voice catalog filters & Studio selection
  const [genderFilter, setGenderFilter] = useState("all");
  const [provinceFilter, setProvinceFilter] = useState("all");
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>("");
  const [selectedEmotion, setSelectedEmotion] = useState<string>("friendly");
  const [selectedStyle, setSelectedStyle] = useState<string>("playful");
  const [speed, setSpeed] = useState<string>("1.0");
  const [previewText, setPreviewText] = useState<string>(EMOTION_PRESETS[3].sampleLine);

  // Real playback + Web Audio API AnalyserNode (only animated during live audio playback)
  const [synthesizing, setSynthesizing] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [synthLatencyMs, setSynthLatencyMs] = useState<number | null>(null);
  const [synthError, setSynthError] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioLevels, setAudioLevels] = useState<number[]>(() => Array(20).fill(0.08));

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const sourceAttachedRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  const loadVoiceInfrastructure = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [lkRes, ttsRes, sttRes, voicesRes] = await Promise.allSettled([
      adminService.getLiveKitStatus(),
      adminService.getTTSStatus(),
      adminService.getSTTStatus(),
      adminService.listTTSVoices(),
    ]);

    if (lkRes.status === "fulfilled") setLivekit(lkRes.value);
    if (ttsRes.status === "fulfilled") {
      setTts(ttsRes.value);
      setSelectedVoiceId((prev) => prev || ttsRes.value.speaker_id);
    }
    if (sttRes.status === "fulfilled") setStt(sttRes.value);
    if (voicesRes.status === "fulfilled") {
      setVoices(voicesRes.value);
      if (voicesRes.value.length > 0) {
        setSelectedVoiceId((prev) => prev || voicesRes.value[0].voice_id);
      }
    }

    if (
      lkRes.status === "rejected" &&
      ttsRes.status === "rejected" &&
      sttRes.status === "rejected"
    ) {
      setError("Không thể tải cấu hình LiveKit / Blaze TTS / STT từ backend.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadVoiceInfrastructure();
    });
    return () => {
      active = false;
    };
  }, [loadVoiceInfrastructure]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
        void audioCtxRef.current.close();
      }
    };
  }, [audioUrl]);

  const stopMeterLoop = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setAudioLevels(Array(20).fill(0.08));
  }, []);

  const startMeterLoop = useCallback(() => {
    const analyser = analyserRef.current;
    if (!analyser) return;
    const bufferLength = analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);

    const tick = () => {
      analyser.getByteFrequencyData(dataArray);
      const bars = 20;
      const step = Math.max(1, Math.floor(bufferLength / bars));
      const next: number[] = [];
      for (let i = 0; i < bars; i++) {
        const val = dataArray[Math.min(i * step, bufferLength - 1)] ?? 0;
        next.push(Math.max(0.08, Math.min(1, val / 220)));
      }
      setAudioLevels(next);
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  }, []);

  const ensureAnalyserConnected = useCallback(() => {
    const audioEl = audioRef.current;
    if (!audioEl || sourceAttachedRef.current) return;
    const Ctx = window.AudioContext;
    if (!Ctx) return;
    const ctx = audioCtxRef.current ?? new Ctx();
    audioCtxRef.current = ctx;
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 64;
    const source = ctx.createMediaElementSource(audioEl);
    source.connect(analyser);
    analyser.connect(ctx.destination);
    analyserRef.current = analyser;
    sourceAttachedRef.current = true;
  }, []);

  const handleSynthesizeAndPlay = async () => {
    const trimmed = previewText.trim();
    if (!trimmed) return;
    setSynthesizing(true);
    setSynthError(null);
    try {
      const { blobUrl, latencyMs } = await adminService.synthesizeVoicePreview({
        text: trimmed,
        speaker_id: selectedVoiceId || tts?.speaker_id,
        speed,
      });
      setSynthLatencyMs(latencyMs);
      setAudioUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return blobUrl;
      });
      setTimeout(() => {
        const audioEl = audioRef.current;
        if (!audioEl) return;
        ensureAnalyserConnected();
        if (audioCtxRef.current?.state === "suspended") {
          void audioCtxRef.current.resume();
        }
        audioEl.play().catch((err) => {
          setSynthError(err instanceof Error ? err.message : "Trình duyệt chặn tự phát âm thanh");
        });
      }, 40);
    } catch (err) {
      setSynthError(
        err instanceof Error ? err.message : "Không thể tổng hợp âm thanh từ Blaze TTS"
      );
    } finally {
      setSynthesizing(false);
    }
  };

  const togglePlayback = () => {
    const audioEl = audioRef.current;
    if (!audioEl || !audioUrl) return;
    if (isPlaying) {
      audioEl.pause();
    } else {
      ensureAnalyserConnected();
      if (audioCtxRef.current?.state === "suspended") {
        void audioCtxRef.current.resume();
      }
      void audioEl.play();
    }
  };

  const genders = useMemo(() => {
    const s = new Set<string>();
    voices.forEach((v) => {
      if (v.gender) s.add(v.gender);
    });
    return Array.from(s);
  }, [voices]);

  const provinces = useMemo(() => {
    const s = new Set<string>();
    voices.forEach((v) => {
      if (v.province) s.add(v.province);
    });
    return Array.from(s).sort();
  }, [voices]);

  const filteredVoices = useMemo(() => {
    return voices.filter((v) => {
      if (genderFilter !== "all" && v.gender !== genderFilter) return false;
      if (provinceFilter !== "all" && v.province !== provinceFilter) return false;
      return true;
    });
  }, [genderFilter, provinceFilter, voices]);

  const activeVoice = useMemo(
    () => voices.find((v) => v.voice_id === selectedVoiceId) ?? null,
    [selectedVoiceId, voices]
  );

  return (
    <div>
      <AdminPageHeader
        title="Voice AI Studio"
        subtitle="Điều phối LiveKit WebRTC, cấu hình speaker Blaze TTS/STT, sắc thái cảm xúc và nghe thử luồng âm thanh thực tế."
        actions={
          <button
            type="button"
            onClick={() => void loadVoiceInfrastructure()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
              fontWeight: 500,
            }}
          >
            <RefreshCw size={14} strokeWidth={1.5} />
            Kiểm tra lại dịch vụ
          </button>
        }
      />

      {error && (
        <div className="mb-6">
          <ErrorBanner message={error} onRetry={() => void loadVoiceInfrastructure()} />
        </div>
      )}

      {/* Realtime Pipeline Status Ledger (3 non-generic service columns) */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-7">
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
        </div>
      ) : (
        <section
          className="grid grid-cols-1 md:grid-cols-3 rounded-lg overflow-hidden mb-7"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          {/* LiveKit */}
          <div className="p-5" style={{ borderRight: "1px solid var(--tw-border)", borderBottom: "1px solid var(--tw-border)" }}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <span className="inline-flex items-center gap-2 text-sm" style={{ fontWeight: 500 }}>
                <Radio size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
                LiveKit WebRTC
              </span>
              <StatusBadge
                label={livekit?.is_configured ? "Hoạt động" : "Chưa cấu hình"}
                tone={livekit?.is_configured ? "success" : "warning"}
              />
            </div>
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Agent Name</dt>
                <dd className="tw-font-mono">{livekit?.agent_name ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Server URL</dt>
                <dd className="tw-font-mono truncate max-w-[190px]">{livekit?.server_url ?? "—"}</dd>
              </div>
            </dl>
          </div>

          {/* Blaze TTS */}
          <div className="p-5" style={{ borderRight: "1px solid var(--tw-border)", borderBottom: "1px solid var(--tw-border)" }}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <span className="inline-flex items-center gap-2 text-sm" style={{ fontWeight: 500 }}>
                <Volume2 size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
                Blaze TTS
              </span>
              <StatusBadge
                label={tts?.is_configured ? "Hoạt động" : "Chưa cấu hình"}
                tone={tts?.is_configured ? "success" : "warning"}
              />
            </div>
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Model / Format</dt>
                <dd className="tw-font-mono">{tts ? `${tts.model} · ${tts.audio_format}` : "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Default Speaker</dt>
                <dd className="tw-font-mono">{tts?.speaker_id ?? "—"}</dd>
              </div>
            </dl>
          </div>

          {/* Blaze STT */}
          <div className="p-5" style={{ borderBottom: "1px solid var(--tw-border)" }}>
            <div className="flex items-center justify-between gap-2 mb-3">
              <span className="inline-flex items-center gap-2 text-sm" style={{ fontWeight: 500 }}>
                <Mic size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
                Blaze STT
              </span>
              <StatusBadge
                label={stt?.is_configured ? "Hoạt động" : "Chưa cấu hình"}
                tone={stt?.is_configured ? "success" : "warning"}
              />
            </div>
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Model</dt>
                <dd className="tw-font-mono">{stt?.model ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Language</dt>
                <dd className="tw-font-mono">{stt?.language ?? "—"}</dd>
              </div>
            </dl>
          </div>
        </section>
      )}

      {/* Main Asymmetric Studio Grid: Left Synthesis Console (7 cols) + Right Speaker Catalog (5 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mb-7">
        {/* Left: Midnight Navy Synthesis & Emotion Studio */}
        <section
          className="lg:col-span-7 rounded-lg p-5 sm:p-6 flex flex-col justify-between"
          style={{
            backgroundColor: "var(--tw-surface-ai)",
            color: "var(--tw-ai-ink)",
            border: "1px solid rgba(255,255,255,0.09)",
          }}
        >
          <div>
            <div className="flex flex-wrap items-center justify-between gap-3 pb-4 mb-5" style={{ borderBottom: "1px solid rgba(255,255,255,0.1)" }}>
              <div className="flex items-center gap-2.5">
                <AudioLines size={18} strokeWidth={1.5} style={{ color: "var(--tw-gold)" }} />
                <div>
                  <h2 className="text-base" style={{ fontWeight: 500 }}>
                    Voice Preview Studio
                  </h2>
                  <p className="text-xs" style={{ color: "var(--tw-ai-ink-muted)" }}>
                    Speaker: <span className="tw-font-mono">{activeVoice?.name || selectedVoiceId || "Chưa chọn"}</span>
                    {activeVoice?.province ? ` · ${activeVoice.province}` : ""}
                  </p>
                </div>
              </div>

              <div className="text-right">
                <span className="text-[11px] block" style={{ color: "var(--tw-ai-ink-muted)" }}>
                  Độ trễ tổng hợp gần nhất
                </span>
                <span className="tw-font-mono tw-tabular text-sm" style={{ color: "var(--tw-gold)", fontWeight: 500 }}>
                  {synthLatencyMs !== null ? `${synthLatencyMs} ms` : "Chưa chạy preview"}
                </span>
              </div>
            </div>

            {/* Emotion Delivery Matrix */}
            <div className="mb-5">
              <p className="text-xs mb-2.5" style={{ color: "var(--tw-ai-ink-muted)", fontWeight: 500 }}>
                Emotion Delivery (6 sắc thái dẫn dắt)
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {EMOTION_PRESETS.map((preset) => {
                  const active = selectedEmotion === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => {
                        setSelectedEmotion(preset.id);
                        setPreviewText(preset.sampleLine);
                      }}
                      className="text-left px-3 py-2.5 rounded-md cursor-pointer transition-colors"
                      style={{
                        backgroundColor: active
                          ? "rgba(204, 168, 107, 0.16)"
                          : "var(--tw-surface-ai-raised)",
                        border: active
                          ? "1px solid rgba(204, 168, 107, 0.65)"
                          : "1px solid rgba(255,255,255,0.08)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-xs" style={{ fontWeight: 500, color: "var(--tw-ai-ink)" }}>
                          {preset.label}
                        </span>
                        <span className="text-[10px]" style={{ color: active ? "#E8CD96" : "var(--tw-ai-ink-muted)" }}>
                          {preset.tag}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] line-clamp-2 leading-snug" style={{ color: "var(--tw-ai-ink-muted)" }}>
                        {preset.cadenceNote}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Conversation Style + Speed */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 mb-5">
              {CONVERSATION_STYLES.map((styleItem) => {
                const active = selectedStyle === styleItem.id;
                return (
                  <button
                    key={styleItem.id}
                    type="button"
                    onClick={() => {
                      setSelectedStyle(styleItem.id);
                      setSpeed(styleItem.speed);
                    }}
                    className="text-left px-3 py-2.5 rounded-md cursor-pointer"
                    style={{
                      backgroundColor: active ? "rgba(82, 163, 126, 0.16)" : "var(--tw-surface-ai-raised)",
                      border: active
                        ? "1px solid rgba(82, 163, 126, 0.65)"
                        : "1px solid rgba(255,255,255,0.08)",
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs" style={{ fontWeight: 500 }}>
                        {styleItem.name}
                      </span>
                      <span className="tw-font-mono text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                        {styleItem.speed}x
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] leading-snug" style={{ color: "var(--tw-ai-ink-muted)" }}>
                      {styleItem.description}
                    </p>
                  </button>
                );
              })}
            </div>

            {/* Speech Script Input */}
            <div className="mb-4">
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <label htmlFor="tw-voice-script" className="text-xs" style={{ color: "var(--tw-ai-ink-muted)" }}>
                  Kịch bản kiểm tra phát âm tiếng Việt
                </label>
                <div className="flex items-center gap-2 text-xs">
                  <Sliders size={13} strokeWidth={1.5} style={{ color: "var(--tw-ai-ink-muted)" }} />
                  <span style={{ color: "var(--tw-ai-ink-muted)" }}>Tốc độ</span>
                  <select
                    value={speed}
                    onChange={(e) => setSpeed(e.target.value)}
                    aria-label="Tốc độ giọng nói"
                    className="rounded px-2 py-0.5 text-xs tw-font-mono"
                    style={{
                      backgroundColor: "var(--tw-surface-ai-raised)",
                      border: "1px solid rgba(255,255,255,0.14)",
                      color: "var(--tw-ai-ink)",
                    }}
                  >
                    {["0.85", "0.95", "1.0", "1.05", "1.15", "1.25"].map((sp) => (
                      <option key={sp} value={sp} style={{ color: "#141E19", backgroundColor: "#FFFFFF" }}>
                        {sp}x
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <textarea
                id="tw-voice-script"
                rows={3}
                value={previewText}
                onChange={(e) => setPreviewText(e.target.value)}
                className="w-full rounded-md px-3 py-2.5 text-sm leading-relaxed"
                style={{
                  backgroundColor: "rgba(10, 17, 29, 0.72)",
                  border: "1px solid rgba(255,255,255,0.14)",
                  color: "var(--tw-ai-ink)",
                }}
              />
            </div>
          </div>

          {/* Live Web Audio Meter + Actions (Strictly driven by AnalyserNode while playing) */}
          <div
            className="rounded-md p-3.5"
            style={{
              backgroundColor: "rgba(10, 17, 29, 0.75)",
              border: "1px solid rgba(255,255,255,0.09)",
            }}
          >
            <div className="flex items-center justify-between gap-3 mb-2.5">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleSynthesizeAndPlay()}
                  disabled={synthesizing || !previewText.trim()}
                  className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs cursor-pointer disabled:opacity-50"
                  style={{
                    backgroundColor: "var(--tw-gold)",
                    color: "#0C1422",
                    fontWeight: 500,
                  }}
                >
                  <Play size={13} strokeWidth={1.75} />
                  {synthesizing ? "Đang tổng hợp..." : "Tổng hợp & Nghe thử"}
                </button>

                {audioUrl && (
                  <button
                    type="button"
                    onClick={togglePlayback}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs cursor-pointer"
                    style={{
                      backgroundColor: "rgba(255,255,255,0.08)",
                      color: "var(--tw-ai-ink)",
                      border: "1px solid rgba(255,255,255,0.14)",
                    }}
                  >
                    {isPlaying ? <Pause size={13} strokeWidth={1.6} /> : <Play size={13} strokeWidth={1.6} />}
                    {isPlaying ? "Tạm dừng" : "Phát lại"}
                  </button>
                )}
              </div>

              <span className="text-[11px] tw-font-mono" style={{ color: "var(--tw-ai-ink-muted)" }}>
                {isPlaying
                  ? "Web Audio Analyser · Live"
                  : audioUrl
                  ? "Âm thanh đã sẵn sàng"
                  : "Không tạo sóng giả khi chờ"}
              </span>
            </div>

            {/* Real Analyser Bars */}
            <div
              className="h-9 flex items-end gap-1 px-1"
              aria-label="Biểu đồ mức âm lượng thực từ audio đang phát"
            >
              {audioLevels.map((lvl, idx) => (
                <div
                  key={idx}
                  className="flex-1 rounded-t-sm transition-[height] duration-75"
                  style={{
                    height: `${Math.round(lvl * 100)}%`,
                    backgroundColor: isPlaying ? "var(--tw-gold)" : "rgba(255,255,255,0.16)",
                  }}
                />
              ))}
            </div>

            <audio
              ref={audioRef}
              src={audioUrl ?? undefined}
              onPlay={() => {
                setIsPlaying(true);
                startMeterLoop();
              }}
              onPause={() => {
                setIsPlaying(false);
                stopMeterLoop();
              }}
              onEnded={() => {
                setIsPlaying(false);
                stopMeterLoop();
              }}
              className="hidden"
            />

            {synthError && (
              <p className="mt-2.5 text-xs" style={{ color: "#F3A3A3" }}>
                {synthError}
              </p>
            )}
          </div>
        </section>

        {/* Right: Speaker Catalog from Blaze TTS */}
        <section
          className="lg:col-span-5 rounded-lg p-5 flex flex-col"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between gap-2 pb-4 mb-4" style={{ borderBottom: "1px solid var(--tw-border)" }}>
            <div>
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Danh sách Speaker ({filteredVoices.length})
              </h2>
              <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                Tải trực tiếp từ GET /api/v1/tts/voices
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 mb-4">
            <select
              value={genderFilter}
              onChange={(e) => setGenderFilter(e.target.value)}
              aria-label="Lọc giới tính speaker"
              className="h-9 px-2.5 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            >
              <option value="all">Tất cả giới tính</option>
              {genders.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>

            <select
              value={provinceFilter}
              onChange={(e) => setProvinceFilter(e.target.value)}
              aria-label="Lọc vùng miền speaker"
              className="h-9 px-2.5 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            >
              <option value="all">Tất cả vùng miền</option>
              {provinces.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
            {loading ? (
              <>
                <SkeletonBlock className="h-14 w-full" />
                <SkeletonBlock className="h-14 w-full" />
                <SkeletonBlock className="h-14 w-full" />
              </>
            ) : filteredVoices.length === 0 ? (
              <p className="py-10 text-center text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                Không có giọng đọc phù hợp với bộ lọc hoặc API chưa trả danh sách voices.
              </p>
            ) : (
              filteredVoices.map((voice) => {
                const selected = voice.voice_id === selectedVoiceId;
                return (
                  <button
                    key={voice.voice_id}
                    type="button"
                    onClick={() => setSelectedVoiceId(voice.voice_id)}
                    className="w-full text-left px-3.5 py-3 rounded-md cursor-pointer transition-colors"
                    style={{
                      backgroundColor: selected ? "var(--tw-accent-tint)" : "var(--tw-bg)",
                      border: selected
                        ? "1px solid var(--tw-accent)"
                        : "1px solid var(--tw-border)",
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm truncate" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                        {voice.name}
                      </span>
                      <span className="tw-font-mono text-[11px] shrink-0" style={{ color: "var(--tw-ink-muted)" }}>
                        {voice.voice_id}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-2 text-[11px]" style={{ color: "var(--tw-ink-secondary)" }}>
                      {voice.gender && <span>{voice.gender}</span>}
                      {voice.province && <span>· {voice.province}</span>}
                      {voice.language && <span>· {voice.language}</span>}
                      {voice.age_group && <span>· {voice.age_group}</span>}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>
      </div>

      <DataSlotNotice
        title="Lịch sử phiên Voice & Average Latency toàn hệ thống"
        detail="FastAPI hiện cung cấp trạng thái LiveKit/TTS/STT và tổng hợp giọng nói trực tiếp. Thời lượng trung bình của các phòng LiveKit trong quá khứ và bảng log cuộc gọi chưa được lưu qua endpoint riêng nên Studio chỉ hiển thị độ trễ thực đo trực tiếp khi bạn tổng hợp giọng nói."
      />
    </div>
  );
}
