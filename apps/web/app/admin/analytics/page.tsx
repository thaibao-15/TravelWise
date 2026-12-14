"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Gauge, Play, RefreshCw } from "lucide-react";
import { adminService } from "@/services/admin.service";
import type {
  AdminCategory,
  AdminConversation,
  AdminPlace,
  AdminTripSummary,
  AdminUser,
  ServiceProbeRecord,
} from "@/types/admin";
import {
  HorizontalBarChart,
  SegmentedBar,
  TimelineAreaChart,
} from "@/components/admin/AdminCharts";
import {
  AdminPageHeader,
  DataSlotNotice,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

function groupByMonth(isoDates: Array<string | null | undefined>) {
  const map = new Map<string, number>();
  isoDates.forEach((raw) => {
    if (!raw) return;
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return;
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    map.set(key, (map.get(key) ?? 0) + 1);
  });
  return Array.from(map.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([label, value]) => ({ label, value }));
}

export default function AdminAnalyticsPage() {
  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [trips, setTrips] = useState<AdminTripSummary[] | null>(null);
  const [conversations, setConversations] = useState<AdminConversation[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Live AI & Voice Latency Benchmark
  const [benchRunning, setBenchRunning] = useState(false);
  const [benchResults, setBenchResults] = useState<ServiceProbeRecord[]>([]);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [pRes, cRes, uRes, tRes, convRes] = await Promise.allSettled([
      adminService.listPlaces(null, 0, 200),
      adminService.listCategories(),
      adminService.listUsers(),
      adminService.listTrips(0, 100),
      adminService.listConversations(0, 100),
    ]);

    if (pRes.status === "fulfilled") setPlaces(pRes.value);
    if (cRes.status === "fulfilled") setCategories(cRes.value);
    setUsers(uRes.status === "fulfilled" ? uRes.value : null);
    setTrips(tRes.status === "fulfilled" ? tRes.value.items : null);
    setConversations(convRes.status === "fulfilled" ? convRes.value : null);

    if (pRes.status === "rejected" && cRes.status === "rejected") {
      setError("Không thể tải dữ liệu phân tích từ FastAPI.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadAnalytics();
    });
    return () => {
      active = false;
    };
  }, [loadAnalytics]);

  const userGrowthPoints = useMemo(() => {
    if (!users) return [];
    return groupByMonth(users.map((u) => u.created_at));
  }, [users]);

  const conversationTrendPoints = useMemo(() => {
    if (!conversations) return [];
    return groupByMonth(conversations.map((c) => c.created_at));
  }, [conversations]);

  const destinationPopularityData = useMemo(() => {
    return [...places]
      .sort((a, b) => (b.review_count ?? 0) - (a.review_count ?? 0))
      .slice(0, 8)
      .map((p) => ({
        label: p.name,
        value: p.review_count ?? 0,
        secondaryLabel: p.rating_avg ? `${p.rating_avg.toFixed(1)}★` : undefined,
      }));
  }, [places]);

  const categoryDistributionData = useMemo(() => {
    const counts = new Map<number, number>();
    places.forEach((p) => {
      if (p.category_id !== null && p.category_id !== undefined) {
        counts.set(p.category_id, (counts.get(p.category_id) ?? 0) + 1);
      }
    });
    return categories
      .map((c) => ({
        label: c.name,
        value: counts.get(c.id) ?? 0,
      }))
      .sort((a, b) => b.value - a.value);
  }, [categories, places]);

  const ratingSegments = useMemo(() => {
    let high = 0;
    let mid = 0;
    let low = 0;
    let unrated = 0;
    places.forEach((p) => {
      if (!p.rating_avg || p.rating_avg <= 0) unrated += 1;
      else if (p.rating_avg >= 4.5) high += 1;
      else if (p.rating_avg >= 3.5) mid += 1;
      else low += 1;
    });
    return [
      { label: "4.5 – 5.0★", value: high, tone: "success" as const },
      { label: "3.5 – 4.4★", value: mid, tone: "accent" as const },
      { label: "< 3.5★", value: low, tone: "warning" as const },
      { label: "Chưa xếp hạng", value: unrated, tone: "muted" as const },
    ];
  }, [places]);

  const tripStatusSegments = useMemo(() => {
    if (!trips) return [];
    let draft = 0;
    let active = 0;
    let completed = 0;
    let other = 0;
    trips.forEach((t) => {
      const s = t.status.toLowerCase();
      if (s === "draft") draft += 1;
      else if (s === "active" || s === "planned") active += 1;
      else if (s === "completed") completed += 1;
      else other += 1;
    });
    return [
      { label: "Đang lập / Active", value: active, tone: "accent" as const },
      { label: "Hoàn thành", value: completed, tone: "success" as const },
      { label: "Bản nháp", value: draft, tone: "gold" as const },
      { label: "Khác", value: other, tone: "muted" as const },
    ];
  }, [trips]);

  const runLiveBenchmark = async () => {
    setBenchRunning(true);
    const next: ServiceProbeRecord[] = [];
    const nowIso = new Date().toISOString();

    const t0 = performance.now();
    try {
      const llm = await adminService.testLLM("Trả lời đúng 1 câu chào du khách bằng tiếng Việt.");
      next.push({
        id: "bench-llm",
        kind: "llm",
        label: `LLM (${llm.data.provider} · ${llm.data.model})`,
        status: "ok",
        latencyMs: llm.latencyMs,
        detail: `${llm.data.response.length} ký tự`,
        timestamp: nowIso,
      });
    } catch (err) {
      next.push({
        id: "bench-llm",
        kind: "llm",
        label: "LLM Generation",
        status: "error",
        latencyMs: Math.round(performance.now() - t0),
        detail: err instanceof Error ? err.message : "Lỗi kết nối",
        timestamp: nowIso,
      });
    }

    const t1 = performance.now();
    try {
      const rag = await adminService.searchRAG("Đà Nẵng Cầu Rồng", 5);
      next.push({
        id: "bench-rag",
        kind: "rag",
        label: "ChromaDB Retrieval (top_k=5)",
        status: "ok",
        latencyMs: rag.latencyMs,
        detail: `${rag.data.results.length} vector chunks`,
        timestamp: nowIso,
      });
    } catch (err) {
      next.push({
        id: "bench-rag",
        kind: "rag",
        label: "ChromaDB Retrieval",
        status: "error",
        latencyMs: Math.round(performance.now() - t1),
        detail: err instanceof Error ? err.message : "Lỗi kết nối",
        timestamp: nowIso,
      });
    }

    const t2 = performance.now();
    try {
      const voiceRes = await adminService.synthesizeVoicePreview({
        text: "TravelWise xin chào bạn.",
      });
      URL.revokeObjectURL(voiceRes.blobUrl);
      next.push({
        id: "bench-tts",
        kind: "tts",
        label: "Blaze TTS Synthesis",
        status: "ok",
        latencyMs: voiceRes.latencyMs,
        detail: "Âm thanh MP3 tổng hợp thành công",
        timestamp: nowIso,
      });
    } catch (err) {
      next.push({
        id: "bench-tts",
        kind: "tts",
        label: "Blaze TTS Synthesis",
        status: "error",
        latencyMs: Math.round(performance.now() - t2),
        detail: err instanceof Error ? err.message : "Lỗi kết nối",
        timestamp: nowIso,
      });
    }

    setBenchResults(next);
    setBenchRunning(false);
  };

  return (
    <div>
      <AdminPageHeader
        title="Phân tích Dữ liệu & Hiệu năng"
        subtitle="Biểu đồ trực quan từ bản ghi người dùng, hành vi lập lịch trình, mức độ phổ biến điểm đến và đo kiểm hiệu năng AI/Voice trực tiếp."
        actions={
          <button
            type="button"
            onClick={() => void loadAnalytics()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
              fontWeight: 500,
            }}
          >
            <RefreshCw size={14} strokeWidth={1.5} />
            Làm mới số liệu
          </button>
        }
      />

      {error && (
        <div className="mb-6">
          <ErrorBanner message={error} onRetry={() => void loadAnalytics()} />
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <SkeletonBlock className="h-64" />
          <SkeletonBlock className="h-64" />
          <SkeletonBlock className="h-64" />
          <SkeletonBlock className="h-64" />
        </div>
      ) : (
        <>
          {/* Row 1: Growth & AI Usage Trends */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <div className="flex items-baseline justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-base" style={{ fontWeight: 500 }}>
                    Tăng trưởng Người dùng theo tháng
                  </h2>
                  <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    {users !== null
                      ? `Tổng ${users.length} tài khoản theo mốc created_at`
                      : "Cần đăng nhập tài khoản quản trị để xem thống kê người dùng"}
                  </p>
                </div>
              </div>
              <TimelineAreaChart
                points={userGrowthPoints}
                emptyLabel={
                  users === null
                    ? "Cần đăng nhập để đọc danh sách người dùng"
                    : "Chưa có dữ liệu mốc thời gian"
                }
              />
            </section>

            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <div className="flex items-baseline justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-base" style={{ fontWeight: 500 }}>
                    Xu hướng Hội thoại AI theo tháng
                  </h2>
                  <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                    {conversations !== null
                      ? `${conversations.length} phiên hội thoại được tạo trong tài khoản`
                      : "Cần đăng nhập để đọc lịch sử hội thoại"}
                  </p>
                </div>
              </div>
              <TimelineAreaChart
                points={conversationTrendPoints}
                emptyLabel={
                  conversations === null
                    ? "Cần đăng nhập để đọc danh sách hội thoại"
                    : "Chưa có hội thoại AI được ghi nhận"
                }
              />
            </section>
          </div>

          {/* Row 2: Destination Popularity & Category Distribution */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <div className="mb-4">
                <h2 className="text-base" style={{ fontWeight: 500 }}>
                  Top Địa điểm theo Lượt đánh giá
                </h2>
                <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                  Sắp xếp theo `review_count` thực tế từ bảng địa điểm
                </p>
              </div>
              <HorizontalBarChart data={destinationPopularityData} unit="đánh giá" />
            </section>

            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <div className="mb-4">
                <h2 className="text-base" style={{ fontWeight: 500 }}>
                  Phân bổ Danh mục Du lịch
                </h2>
                <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                  Số lượng địa điểm thuộc từng nhóm danh mục
                </p>
              </div>
              <HorizontalBarChart data={categoryDistributionData} unit="điểm" />
            </section>
          </div>

          {/* Row 3: Rating Tiers & Trip Status */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <h2 className="text-base mb-1" style={{ fontWeight: 500 }}>
                Chất lượng Điểm đến theo Điểm xếp hạng
              </h2>
              <p className="text-xs mb-4" style={{ color: "var(--tw-ink-muted)" }}>
                Phân tầng từ {places.length} địa điểm hiện có
              </p>
              <SegmentedBar segments={ratingSegments} />
            </section>

            <section
              className="rounded-lg p-5"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
              }}
            >
              <h2 className="text-base mb-1" style={{ fontWeight: 500 }}>
                Trạng thái Lịch trình (Trips)
              </h2>
              <p className="text-xs mb-4" style={{ color: "var(--tw-ink-muted)" }}>
                {trips !== null
                  ? `Phân bổ từ ${trips.length} hành trình đang tải`
                  : "Cần đăng nhập để đọc danh sách chuyến đi"}
              </p>
              <SegmentedBar segments={tripStatusSegments} />
            </section>
          </div>
        </>
      )}

      {/* Live AI & Voice Performance Benchmark */}
      <section
        className="rounded-lg p-5 mb-6"
        style={{
          backgroundColor: "var(--tw-surface)",
          border: "1px solid var(--tw-border)",
        }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 mb-4" style={{ borderBottom: "1px solid var(--tw-border)" }}>
          <div className="flex items-center gap-2">
            <Gauge size={17} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
            <div>
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Đo hiệu năng AI & Voice AI trực tiếp
              </h2>
              <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                Đo thời gian phản hồi thực tế qua HTTP roundtrip tới LLM, ChromaDB và Blaze TTS.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void runLiveBenchmark()}
            disabled={benchRunning}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs cursor-pointer disabled:opacity-50"
            style={{
              backgroundColor: "var(--tw-accent)",
              color: "var(--tw-accent-ink)",
              fontWeight: 500,
            }}
          >
            <Play size={13} strokeWidth={1.7} />
            {benchRunning ? "Đang đo 3 dịch vụ..." : "Chạy Benchmark trực tiếp"}
          </button>
        </div>

        {benchResults.length === 0 ? (
          <div className="py-6 text-center">
            <Activity size={18} strokeWidth={1.5} className="mx-auto mb-1.5" style={{ color: "var(--tw-ink-muted)" }} />
            <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
              Nhấn &ldquo;Chạy Benchmark trực tiếp&rdquo; để ghi nhận độ trễ thực (ms) từ backend hiện hành.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="tw-table">
              <thead>
                <tr>
                  <th>Dịch vụ</th>
                  <th>Trạng thái</th>
                  <th>Chi tiết</th>
                  <th className="text-right">Độ trễ thực</th>
                </tr>
              </thead>
              <tbody>
                {benchResults.map((row) => (
                  <tr key={row.id}>
                    <td style={{ fontWeight: 500 }}>{row.label}</td>
                    <td>
                      <StatusBadge
                        label={row.status === "ok" ? "Đạt" : "Lỗi"}
                        tone={row.status === "ok" ? "success" : "danger"}
                      />
                    </td>
                    <td className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                      {row.detail}
                    </td>
                    <td className="text-right tw-font-mono tw-tabular text-xs" style={{ fontWeight: 500 }}>
                      {row.latencyMs} ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <DataSlotNotice
        title="Thống kê Voice Session toàn hệ thống"
        detail="Tất cả biểu đồ trên trang này được tính hoàn toàn từ bản ghi thực tế của FastAPI. Riêng nhật ký chi tiết các phòng LiveKit (thời lượng cuộc gọi, tỷ lệ hoàn thành quiz theo phiên) sẽ tự động hiển thị khi backend lưu bảng thống kê phiên thoại."
      />
    </div>
  );
}
