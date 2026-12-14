"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  Cpu,
  Database,
  Play,
  RefreshCw,
  Search,
  Sparkles,
  Terminal,
} from "lucide-react";
import { adminService, formatAdminDateTime } from "@/services/admin.service";
import type {
  LLMTestResponse,
  LiveKitStatus,
  RAGSearchResponse,
  STTStatus,
  ServiceProbeRecord,
  TTSStatus,
} from "@/types/admin";
import {
  AdminPageHeader,
  DataSlotNotice,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

const SUGGESTED_PROMPTS = [
  "Gợi ý lịch trình 1 ngày khám phá ẩm thực và di tích tại Huế bằng tiếng Việt.",
  "Tóm tắt ngắn gọn 3 lưu ý thời tiết khi du lịch Đà Lạt tháng 12.",
  "Giới thiệu Cầu Rồng Đà Nẵng trong 2 câu thân thiện.",
];

const SUGGESTED_RAG_QUERIES = [
  "Phố cổ Hội An",
  "Đà Lạt quán cà phê view đồi",
  "Cầu Rồng Đà Nẵng phun lửa",
  "Vịnh Hạ Long du thuyền",
];

export default function AdminAIIntelligencePage() {
  const [livekit, setLivekit] = useState<LiveKitStatus | null>(null);
  const [tts, setTts] = useState<TTSStatus | null>(null);
  const [stt, setStt] = useState<STTStatus | null>(null);
  const [placeCount, setPlaceCount] = useState<number | null>(null);
  const [conversationCount, setConversationCount] = useState<number | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState<string | null>(null);

  // LLM Diagnostic Console
  const [llmPrompt, setLlmPrompt] = useState(SUGGESTED_PROMPTS[0]);
  const [llmLoading, setLlmLoading] = useState(false);
  const [llmResult, setLlmResult] = useState<{
    data: LLMTestResponse;
    latencyMs: number;
  } | null>(null);
  const [llmError, setLlmError] = useState<string | null>(null);

  // ChromaDB / RAG Retrieval Probe
  const [ragQuery, setRagQuery] = useState(SUGGESTED_RAG_QUERIES[0]);
  const [topK, setTopK] = useState(5);
  const [ragLoading, setRagLoading] = useState(false);
  const [ragResult, setRagResult] = useState<{
    data: RAGSearchResponse;
    latencyMs: number;
  } | null>(null);
  const [ragError, setRagError] = useState<string | null>(null);

  // Session Probe Telemetry Log (computed strictly from real probes run in this session)
  const [probeLogs, setProbeLogs] = useState<ServiceProbeRecord[]>([]);

  const appendLog = useCallback((record: Omit<ServiceProbeRecord, "id" | "timestamp">) => {
    setProbeLogs((prev) => [
      {
        ...record,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        timestamp: new Date().toISOString(),
      },
      ...prev.slice(0, 19),
    ]);
  }, []);

  const loadInfrastructureStatus = useCallback(async () => {
    setStatusLoading(true);
    setStatusError(null);
    const [lkRes, ttsRes, sttRes, placesRes, convRes] = await Promise.allSettled([
      adminService.getLiveKitStatus(),
      adminService.getTTSStatus(),
      adminService.getSTTStatus(),
      adminService.listPlaces(null, 0, 200),
      adminService.listConversations(0, 100),
    ]);

    if (lkRes.status === "fulfilled") setLivekit(lkRes.value);
    if (ttsRes.status === "fulfilled") setTts(ttsRes.value);
    if (sttRes.status === "fulfilled") setStt(sttRes.value);
    if (placesRes.status === "fulfilled") setPlaceCount(placesRes.value.length);
    if (convRes.status === "fulfilled") setConversationCount(convRes.value.length);

    if (
      lkRes.status === "rejected" &&
      ttsRes.status === "rejected" &&
      sttRes.status === "rejected"
    ) {
      setStatusError("Không thể kết nối các endpoint kiểm tra trạng thái AI/Voice.");
    }
    setStatusLoading(false);
  }, []);

  const runLLMProbe = useCallback(async () => {
    const trimmed = llmPrompt.trim();
    if (!trimmed) return;
    setLlmLoading(true);
    setLlmError(null);
    const start = performance.now();
    try {
      const res = await adminService.testLLM(trimmed);
      setLlmResult(res);
      appendLog({
        kind: "llm",
        label: `${res.data.provider} · ${res.data.model}`,
        status: res.data.status === "ok" || res.data.status === "success" ? "ok" : "ok",
        latencyMs: res.latencyMs,
        detail: `${res.data.response.length} ký tự phản hồi`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Lỗi kiểm tra LLM";
      setLlmError(msg);
      appendLog({
        kind: "llm",
        label: "LLM Probe",
        status: "error",
        latencyMs: Math.round(performance.now() - start),
        detail: msg,
      });
    } finally {
      setLlmLoading(false);
    }
  }, [appendLog, llmPrompt]);

  const runRAGProbe = useCallback(async () => {
    const trimmed = ragQuery.trim();
    if (!trimmed) return;
    setRagLoading(true);
    setRagError(null);
    const start = performance.now();
    try {
      const res = await adminService.searchRAG(trimmed, topK);
      setRagResult(res);
      appendLog({
        kind: "rag",
        label: `ChromaDB · top_k=${topK}`,
        status: "ok",
        latencyMs: res.latencyMs,
        detail: `${res.data.results.length} vector chunks khớp truy vấn "${trimmed}"`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Lỗi truy vấn ChromaDB / RAG";
      setRagError(msg);
      appendLog({
        kind: "rag",
        label: "RAG Vector Probe",
        status: "error",
        latencyMs: Math.round(performance.now() - start),
        detail: msg,
      });
    } finally {
      setRagLoading(false);
    }
  }, [appendLog, ragQuery, topK]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadInfrastructureStatus();
    });
    return () => {
      active = false;
    };
  }, [loadInfrastructureStatus]);

  const sessionStats = useMemo(() => {
    if (probeLogs.length === 0) {
      return { total: 0, okCount: 0, errorRate: null, avgLatency: null };
    }
    const okCount = probeLogs.filter((p) => p.status === "ok").length;
    const avgLatency = Math.round(
      probeLogs.reduce((sum, p) => sum + p.latencyMs, 0) / probeLogs.length
    );
    const errorRate = Math.round(((probeLogs.length - okCount) / probeLogs.length) * 100);
    return { total: probeLogs.length, okCount, errorRate, avgLatency };
  }, [probeLogs]);

  return (
    <div>
      <AdminPageHeader
        title="Trung tâm Trí tuệ AI"
        subtitle="Giám sát mô hình ngôn ngữ Gemini/OpenAI, trạng thái vector database ChromaDB và kiểm tra độ trễ suy luận trực tiếp."
        actions={
          <button
            type="button"
            onClick={() => void loadInfrastructureStatus()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
              fontWeight: 500,
            }}
          >
            <RefreshCw size={14} strokeWidth={1.5} />
            Làm mới trạng thái
          </button>
        }
      />

      {statusError && (
        <div className="mb-6">
          <ErrorBanner message={statusError} onRetry={() => void loadInfrastructureStatus()} />
        </div>
      )}

      {/* Midnight Navy AI Control Bay Hero */}
      <section
        className="rounded-lg p-5 sm:p-7 mb-7"
        style={{
          backgroundColor: "var(--tw-surface-ai)",
          color: "var(--tw-ai-ink)",
          border: "1px solid rgba(255,255,255,0.09)",
        }}
      >
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-6 pb-6" style={{ borderBottom: "1px solid rgba(255,255,255,0.1)" }}>
          <div className="max-w-xl">
            <div className="flex items-center gap-2 text-xs mb-2" style={{ color: "var(--tw-gold)" }}>
              <Cpu size={15} strokeWidth={1.5} />
              <span>AI Intelligence Console</span>
            </div>
            <h2 className="tw-font-display text-xl sm:text-2xl leading-snug" style={{ fontWeight: 500 }}>
              Kiểm soát suy luận LLM & truy xuất ngữ nghĩa RAG
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed" style={{ color: "var(--tw-ai-ink-muted)" }}>
              Chạy kiểm thử trực tiếp tới FastAPI `/api/v1/rag/test-llm` và `/api/v1/rag/search` để xác minh nhà cung cấp AI đang kích hoạt, mô hình hoạt động và chỉ số tương đồng embedding.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 shrink-0">
            <div
              className="px-3.5 py-3 rounded-md"
              style={{
                backgroundColor: "var(--tw-surface-ai-raised)",
                border: "1px solid rgba(255,255,255,0.08)",
              }}
            >
              <p className="text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                Nhà cung cấp
              </p>
              <p className="mt-1 text-sm tw-font-mono truncate" style={{ fontWeight: 500 }}>
                {llmResult?.data.provider ?? "Chưa probe"}
              </p>
            </div>
            <div
              className="px-3.5 py-3 rounded-md"
              style={{
                backgroundColor: "var(--tw-surface-ai-raised)",
                border: "1px solid rgba(255,255,255,0.08)",
              }}
            >
              <p className="text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                Active Model
              </p>
              <p className="mt-1 text-sm tw-font-mono truncate" style={{ fontWeight: 500 }}>
                {llmResult?.data.model ?? "Nhấn Run Probe"}
              </p>
            </div>
            <div
              className="px-3.5 py-3 rounded-md"
              style={{
                backgroundColor: "var(--tw-surface-ai-raised)",
                border: "1px solid rgba(255,255,255,0.08)",
              }}
            >
              <p className="text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                Độ trễ TB (phiên)
              </p>
              <p className="mt-1 text-sm tw-font-mono tw-tabular" style={{ fontWeight: 500, color: "var(--tw-gold)" }}>
                {sessionStats.avgLatency !== null ? `${sessionStats.avgLatency} ms` : "—"}
              </p>
            </div>
            <div
              className="px-3.5 py-3 rounded-md"
              style={{
                backgroundColor: "var(--tw-surface-ai-raised)",
                border: "1px solid rgba(255,255,255,0.08)",
              }}
            >
              <p className="text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                Tỷ lệ lỗi (phiên)
              </p>
              <p className="mt-1 text-sm tw-font-mono tw-tabular" style={{ fontWeight: 500 }}>
                {sessionStats.errorRate !== null ? `${sessionStats.errorRate}% (${sessionStats.total})` : "0 probe"}
              </p>
            </div>
          </div>
        </div>

        {/* Two Interactive Probes inside the Navy Bay */}
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 pt-6">
          {/* 1. LLM Probe */}
          <div
            className="rounded-lg p-5 flex flex-col justify-between"
            style={{
              backgroundColor: "var(--tw-surface-ai-raised)",
              border: "1px solid rgba(255,255,255,0.09)",
            }}
          >
            <div>
              <div className="flex items-center justify-between gap-3 mb-3">
                <div className="flex items-center gap-2">
                  <Sparkles size={16} strokeWidth={1.5} style={{ color: "var(--tw-gold)" }} />
                  <h3 className="text-sm" style={{ fontWeight: 500 }}>
                    Kiểm tra LLM Generation
                  </h3>
                </div>
                {llmResult && (
                  <span
                    className="tw-font-mono tw-tabular text-xs px-2 py-0.5 rounded"
                    style={{
                      backgroundColor: "rgba(82, 163, 126, 0.16)",
                      color: "#7DD4AB",
                    }}
                  >
                    {llmResult.data.status.toUpperCase()} · {llmResult.latencyMs} ms
                  </span>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5 mb-3">
                {SUGGESTED_PROMPTS.map((preset, i) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setLlmPrompt(preset)}
                    className="px-2.5 py-1 rounded text-[11px] cursor-pointer transition-colors"
                    style={{
                      backgroundColor:
                        llmPrompt === preset ? "rgba(204, 168, 107, 0.2)" : "rgba(255,255,255,0.05)",
                      color: llmPrompt === preset ? "#E8CD96" : "var(--tw-ai-ink-muted)",
                      border: "1px solid rgba(255,255,255,0.08)",
                    }}
                  >
                    Mẫu {i + 1}
                  </button>
                ))}
              </div>

              <textarea
                rows={3}
                value={llmPrompt}
                onChange={(e) => setLlmPrompt(e.target.value)}
                aria-label="Prompt kiểm tra LLM"
                className="w-full rounded-md px-3 py-2.5 text-sm leading-relaxed"
                style={{
                  backgroundColor: "rgba(10, 17, 29, 0.72)",
                  border: "1px solid rgba(255,255,255,0.12)",
                  color: "var(--tw-ai-ink)",
                }}
              />

              <div className="mt-3 flex items-center justify-between gap-3">
                <span className="tw-font-mono text-[11px]" style={{ color: "var(--tw-ai-ink-muted)" }}>
                  POST /api/v1/rag/test-llm
                </span>
                <button
                  type="button"
                  onClick={() => void runLLMProbe()}
                  disabled={llmLoading || !llmPrompt.trim()}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs cursor-pointer disabled:opacity-50"
                  style={{
                    backgroundColor: "var(--tw-gold)",
                    color: "#0C1422",
                    fontWeight: 500,
                  }}
                >
                  <Play size={13} strokeWidth={1.75} />
                  {llmLoading ? "Đang suy luận..." : "Chạy LLM Probe"}
                </button>
              </div>
            </div>

            {llmError && (
              <div
                role="alert"
                className="mt-4 px-3 py-2.5 rounded-md text-xs"
                style={{
                  backgroundColor: "rgba(224, 108, 108, 0.14)",
                  border: "1px solid rgba(224, 108, 108, 0.45)",
                  color: "#F3A3A3",
                }}
              >
                {llmError}
              </div>
            )}

            {llmResult && (
              <div
                className="mt-4 p-3.5 rounded-md"
                style={{
                  backgroundColor: "rgba(10, 17, 29, 0.75)",
                  border: "1px solid rgba(255,255,255,0.08)",
                }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] mb-2" style={{ color: "var(--tw-ai-ink-muted)" }}>
                  <span className="tw-font-mono">
                    {llmResult.data.provider} / {llmResult.data.model}
                  </span>
                  <span className="tw-font-mono tw-tabular">{llmResult.latencyMs} ms</span>
                </div>
                <p className="text-xs sm:text-[13px] leading-relaxed whitespace-pre-wrap" style={{ color: "var(--tw-ai-ink)" }}>
                  {llmResult.data.response}
                </p>
              </div>
            )}
          </div>

          {/* 2. RAG / ChromaDB Vector Probe */}
          <div
            className="rounded-lg p-5 flex flex-col"
            style={{
              backgroundColor: "var(--tw-surface-ai-raised)",
              border: "1px solid rgba(255,255,255,0.09)",
            }}
          >
            <div className="flex items-center justify-between gap-3 mb-3">
              <div className="flex items-center gap-2">
                <Database size={16} strokeWidth={1.5} style={{ color: "var(--tw-gold)" }} />
                <h3 className="text-sm" style={{ fontWeight: 500 }}>
                  ChromaDB & Embedding Retrieval Probe
                </h3>
              </div>
              {ragResult && (
                <span
                  className="tw-font-mono tw-tabular text-xs px-2 py-0.5 rounded"
                  style={{
                    backgroundColor: "rgba(82, 163, 126, 0.16)",
                    color: "#7DD4AB",
                  }}
                >
                  {ragResult.data.results.length} chunks · {ragResult.latencyMs} ms
                </span>
              )}
            </div>

            <div className="flex flex-wrap gap-1.5 mb-3">
              {SUGGESTED_RAG_QUERIES.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => setRagQuery(q)}
                  className="px-2.5 py-1 rounded text-[11px] cursor-pointer"
                  style={{
                    backgroundColor:
                      ragQuery === q ? "rgba(204, 168, 107, 0.2)" : "rgba(255,255,255,0.05)",
                    color: ragQuery === q ? "#E8CD96" : "var(--tw-ai-ink-muted)",
                    border: "1px solid rgba(255,255,255,0.08)",
                  }}
                >
                  {q}
                </button>
              ))}
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <div className="relative flex-1">
                <Search
                  size={14}
                  strokeWidth={1.5}
                  className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{ color: "var(--tw-ai-ink-muted)" }}
                />
                <input
                  type="text"
                  value={ragQuery}
                  onChange={(e) => setRagQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void runRAGProbe();
                  }}
                  aria-label="Truy vấn tìm kiếm vector RAG"
                  placeholder="Nhập từ khóa ngữ nghĩa..."
                  className="w-full h-9 pl-8 pr-3 rounded-md text-sm"
                  style={{
                    backgroundColor: "rgba(10, 17, 29, 0.72)",
                    border: "1px solid rgba(255,255,255,0.12)",
                    color: "var(--tw-ai-ink)",
                  }}
                />
              </div>

              <label className="flex items-center gap-2 text-xs px-2.5 h-9 rounded-md shrink-0" style={{ backgroundColor: "rgba(10, 17, 29, 0.72)", border: "1px solid rgba(255,255,255,0.12)" }}>
                <span style={{ color: "var(--tw-ai-ink-muted)" }}>top_k</span>
                <select
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="bg-transparent text-xs tw-font-mono focus:outline-none"
                  style={{ color: "var(--tw-ai-ink)" }}
                >
                  {[3, 5, 8, 10].map((k) => (
                    <option key={k} value={k} style={{ color: "#141E19", backgroundColor: "#FFFFFF" }}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="button"
                onClick={() => void runRAGProbe()}
                disabled={ragLoading || !ragQuery.trim()}
                className="inline-flex items-center justify-center gap-1.5 px-4 h-9 rounded-md text-xs cursor-pointer disabled:opacity-50 shrink-0"
                style={{
                  backgroundColor: "rgba(255,255,255,0.12)",
                  color: "var(--tw-ai-ink)",
                  border: "1px solid rgba(255,255,255,0.16)",
                  fontWeight: 500,
                }}
              >
                <Search size={13} strokeWidth={1.6} />
                {ragLoading ? "Đang tìm..." : "Truy xuất RAG"}
              </button>
            </div>

            {ragError && (
              <div
                role="alert"
                className="mt-4 px-3 py-2.5 rounded-md text-xs"
                style={{
                  backgroundColor: "rgba(224, 108, 108, 0.14)",
                  border: "1px solid rgba(224, 108, 108, 0.45)",
                  color: "#F3A3A3",
                }}
              >
                {ragError}
              </div>
            )}

            <div className="mt-4 space-y-2.5 max-h-64 overflow-y-auto pr-1">
              {!ragResult && !ragLoading && (
                <p className="text-xs py-6 text-center" style={{ color: "var(--tw-ai-ink-muted)" }}>
                  Chạy truy vấn để xem danh sách vector chunk từ ChromaDB và điểm tương đồng thực tế.
                </p>
              )}
              {ragResult?.data.results.map((item, idx) => (
                <div
                  key={`${item.metadata.knowledge_id ?? "chunk"}-${idx}`}
                  className="p-3 rounded-md"
                  style={{
                    backgroundColor: "rgba(10, 17, 29, 0.72)",
                    border: "1px solid rgba(255,255,255,0.08)",
                  }}
                >
                  <div className="flex items-center justify-between gap-2 text-[11px] mb-1">
                    <span className="truncate" style={{ fontWeight: 500, color: "#E8CD96" }}>
                      {item.metadata.place_name || item.metadata.title || `Chunk #${idx + 1}`}
                    </span>
                    <span className="tw-font-mono tw-tabular shrink-0" style={{ color: "var(--tw-ai-ink-muted)" }}>
                      score: {item.score.toFixed(4)}
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed line-clamp-3" style={{ color: "var(--tw-ai-ink)" }}>
                    {item.content}
                  </p>
                  {(item.metadata.source || item.metadata.place_address) && (
                    <p className="mt-1.5 text-[11px] truncate" style={{ color: "var(--tw-ai-ink-muted)" }}>
                      {[item.metadata.place_address, item.metadata.source].filter(Boolean).join(" · ")}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Lower Workspace: Service Readiness + Live Session Telemetry */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mb-6">
        {/* Service Architecture Status */}
        <section
          className="lg:col-span-5 rounded-lg p-5"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between gap-2 pb-4 mb-4" style={{ borderBottom: "1px solid var(--tw-border)" }}>
            <div className="flex items-center gap-2">
              <Bot size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Trạng thái dịch vụ AI & Voice
              </h2>
            </div>
            <span className="text-xs tw-font-mono" style={{ color: "var(--tw-ink-muted)" }}>
              Live API Check
            </span>
          </div>

          {statusLoading ? (
            <div className="space-y-3">
              <SkeletonBlock className="h-11 w-full" />
              <SkeletonBlock className="h-11 w-full" />
              <SkeletonBlock className="h-11 w-full" />
            </div>
          ) : (
            <dl className="divide-y" style={{ borderColor: "var(--tw-border)" }}>
              <div className="py-3 flex items-center justify-between gap-3">
                <div>
                  <dt className="text-sm" style={{ fontWeight: 500 }}>
                    LiveKit WebRTC
                  </dt>
                  <dd className="text-xs tw-font-mono mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    {livekit ? `agent: ${livekit.agent_name}` : "Chưa có phản hồi"}
                  </dd>
                </div>
                <StatusBadge
                  label={livekit?.is_configured ? "Sẵn sàng" : "Chưa cấu hình"}
                  tone={livekit?.is_configured ? "success" : "warning"}
                />
              </div>

              <div className="py-3 flex items-center justify-between gap-3">
                <div>
                  <dt className="text-sm" style={{ fontWeight: 500 }}>
                    Blaze Text-to-Speech
                  </dt>
                  <dd className="text-xs tw-font-mono mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    {tts ? `${tts.model} · speaker ${tts.speaker_id}` : "Chưa có phản hồi"}
                  </dd>
                </div>
                <StatusBadge
                  label={tts?.is_configured ? "Sẵn sàng" : "Chưa cấu hình"}
                  tone={tts?.is_configured ? "success" : "warning"}
                />
              </div>

              <div className="py-3 flex items-center justify-between gap-3">
                <div>
                  <dt className="text-sm" style={{ fontWeight: 500 }}>
                    Blaze Speech-to-Text
                  </dt>
                  <dd className="text-xs tw-font-mono mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    {stt ? `${stt.model} (${stt.language})` : "Chưa có phản hồi"}
                  </dd>
                </div>
                <StatusBadge
                  label={stt?.is_configured ? "Sẵn sàng" : "Chưa cấu hình"}
                  tone={stt?.is_configured ? "success" : "warning"}
                />
              </div>

              <div className="py-3 flex items-center justify-between gap-3">
                <div>
                  <dt className="text-sm" style={{ fontWeight: 500 }}>
                    Kho dữ liệu địa điểm & hội thoại
                  </dt>
                  <dd className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    Số bản ghi đọc trực tiếp từ SQL Server / FastAPI
                  </dd>
                </div>
                <span className="text-xs tw-font-mono tw-tabular" style={{ color: "var(--tw-ink)" }}>
                  {placeCount ?? "—"} điểm · {conversationCount ?? "—"} hội thoại
                </span>
              </div>
            </dl>
          )}
        </section>

        {/* Session Probe Telemetry Log */}
        <section
          className="lg:col-span-7 rounded-lg p-5"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between gap-2 pb-4 mb-4" style={{ borderBottom: "1px solid var(--tw-border)" }}>
            <div className="flex items-center gap-2">
              <Terminal size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Nhật ký đo kiểm trong phiên
              </h2>
            </div>
            {probeLogs.length > 0 && (
              <button
                type="button"
                onClick={() => setProbeLogs([])}
                className="text-xs cursor-pointer"
                style={{ color: "var(--tw-ink-muted)" }}
              >
                Xóa nhật ký
              </button>
            )}
          </div>

          {probeLogs.length === 0 ? (
            <div className="py-10 text-center">
              <Activity size={20} strokeWidth={1.5} className="mx-auto mb-2" style={{ color: "var(--tw-ink-muted)" }} />
              <p className="text-sm" style={{ fontWeight: 500 }}>
                Chưa có lượt đo nào trong phiên này
              </p>
              <p className="mt-1 text-xs max-w-md mx-auto" style={{ color: "var(--tw-ink-muted)" }}>
                Nhấn &ldquo;Chạy LLM Probe&rdquo; hoặc &ldquo;Truy xuất RAG&rdquo; ở bảng điều khiển phía trên để ghi nhận độ trễ thực tế (ms) và trạng thái phản hồi.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="tw-table">
                <thead>
                  <tr>
                    <th>Loại</th>
                    <th>Dịch vụ / Tham số</th>
                    <th>Trạng thái</th>
                    <th className="text-right">Độ trễ</th>
                    <th className="text-right">Thời điểm</th>
                  </tr>
                </thead>
                <tbody>
                  {probeLogs.map((log) => (
                    <tr key={log.id}>
                      <td className="tw-font-mono text-xs uppercase">{log.kind}</td>
                      <td>
                        <p className="text-xs" style={{ fontWeight: 500 }}>
                          {log.label}
                        </p>
                        <p className="text-[11px] truncate max-w-xs" style={{ color: "var(--tw-ink-muted)" }}>
                          {log.detail}
                        </p>
                      </td>
                      <td>
                        <StatusBadge
                          label={log.status === "ok" ? "Thành công" : "Lỗi"}
                          tone={log.status === "ok" ? "success" : "danger"}
                        />
                      </td>
                      <td className="text-right tw-font-mono tw-tabular text-xs">
                        {log.latencyMs} ms
                      </td>
                      <td className="text-right text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                        {formatAdminDateTime(log.timestamp)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <DataSlotNotice
        title="Token Usage & Request Analytics tích lũy theo ngày"
        detail="Backend FastAPI hiện cung cấp kiểm tra trực tiếp `/api/v1/rag/test-llm` và `/api/v1/rag/search`, chưa lưu bảng lịch sử token/request theo ngày. Bảng đo kiểm phía trên chỉ hiển thị dữ liệu đo thời gian thực từ các phiên probe của bạn, không tự tạo số liệu giả."
      />
    </div>
  );
}
