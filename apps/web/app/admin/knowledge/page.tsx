"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  Database,
  MapPin,
  Plus,
  Search,
  Sparkles,
} from "lucide-react";
import { adminService, formatAdminDateTime } from "@/services/admin.service";
import type {
  AdminKnowledgeArticle,
  AdminKnowledgeCreate,
  AdminPlace,
  RAGSearchResponse,
} from "@/types/admin";
import {
  AdminModal,
  AdminPageHeader,
  DataSlotNotice,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

export default function AdminKnowledgeBasePage() {
  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [placeFilter, setPlaceFilter] = useState("");
  const [selectedPlaceId, setSelectedPlaceId] = useState<number | null>(null);
  const [articles, setArticles] = useState<AdminKnowledgeArticle[]>([]);
  const [loadingPlaces, setLoadingPlaces] = useState(true);
  const [loadingArticles, setLoadingArticles] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // RAG Retrieval Tester
  const [ragQuery, setRagQuery] = useState("");
  const [ragLoading, setRagLoading] = useState(false);
  const [ragResult, setRagResult] = useState<{
    data: RAGSearchResponse;
    latencyMs: number;
  } | null>(null);
  const [ragError, setRagError] = useState<string | null>(null);

  // Add Knowledge Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [form, setForm] = useState<{
    title: string;
    content: string;
    source: string;
  }>({
    title: "",
    content: "",
    source: "TravelWise Editorial",
  });

  const loadPlaces = useCallback(async () => {
    setLoadingPlaces(true);
    setError(null);
    try {
      const data = await adminService.listPlaces(null, 0, 200);
      setPlaces(data);
      if (data.length > 0) {
        setSelectedPlaceId((prev) => prev ?? data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách điểm đến");
    } finally {
      setLoadingPlaces(false);
    }
  }, []);

  const loadKnowledgeForPlace = useCallback(async (placeId: number) => {
    setLoadingArticles(true);
    setError(null);
    try {
      const list = await adminService.getPlaceKnowledge(placeId);
      setArticles(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải tri thức địa điểm");
    } finally {
      setLoadingArticles(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadPlaces();
    });
    return () => {
      active = false;
    };
  }, [loadPlaces]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active && selectedPlaceId !== null) {
        void loadKnowledgeForPlace(selectedPlaceId);
      }
    });
    return () => {
      active = false;
    };
  }, [loadKnowledgeForPlace, selectedPlaceId]);

  const filteredPlaces = useMemo(() => {
    const q = placeFilter.trim().toLowerCase();
    if (!q) return places;
    return places.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        (p.address ?? "").toLowerCase().includes(q)
    );
  }, [placeFilter, places]);

  const selectedPlace = useMemo(
    () => places.find((p) => p.id === selectedPlaceId) ?? null,
    [places, selectedPlaceId]
  );

  const handleRunRetrieval = async () => {
    const q = ragQuery.trim();
    if (!q) return;
    setRagLoading(true);
    setRagError(null);
    try {
      const res = await adminService.searchRAG(q, 5);
      setRagResult(res);
    } catch (err) {
      setRagError(err instanceof Error ? err.message : "Lỗi truy vấn vector RAG");
    } finally {
      setRagLoading(false);
    }
  };

  const handleCreateArticle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlaceId || !form.title.trim() || !form.content.trim()) return;
    setSaving(true);
    setSaveError(null);
    try {
      const payload: AdminKnowledgeCreate = {
        place_id: selectedPlaceId,
        title: form.title.trim(),
        content: form.content.trim(),
        source: form.source.trim() || null,
      };
      const created = await adminService.createPlaceKnowledge(selectedPlaceId, payload);
      setArticles((prev) => [created, ...prev]);
      setForm({
        title: "",
        content: "",
        source: "TravelWise Editorial",
      });
      setModalOpen(false);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Không thể lưu bài viết tri thức");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Kho tri thức RAG"
        subtitle="Quản lý tài liệu chuyên sâu theo từng địa điểm, nguồn trích dẫn và kiểm tra khả năng truy xuất ngữ nghĩa trong ChromaDB."
        actions={
          <button
            type="button"
            disabled={!selectedPlaceId}
            onClick={() => {
              setSaveError(null);
              setModalOpen(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md text-xs cursor-pointer disabled:opacity-50"
            style={{
              backgroundColor: "var(--tw-accent)",
              color: "var(--tw-accent-ink)",
              fontWeight: 500,
            }}
          >
            <Plus size={15} strokeWidth={1.6} />
            Thêm bài tri thức
          </button>
        }
      />

      {error && (
        <div className="mb-6">
          <ErrorBanner message={error} onRetry={() => void loadPlaces()} />
        </div>
      )}

      {/* Main Split Workspace: Place Picker (4 cols) + Knowledge Documents & RAG Probe (8 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mb-7">
        {/* Left: Destination Index */}
        <aside
          className="lg:col-span-4 rounded-lg p-4 flex flex-col"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="relative mb-3">
            <Search
              size={14}
              strokeWidth={1.5}
              className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              style={{ color: "var(--tw-ink-muted)" }}
            />
            <input
              type="search"
              value={placeFilter}
              onChange={(e) => setPlaceFilter(e.target.value)}
              placeholder="Tìm địa điểm để xem tài liệu..."
              aria-label="Tìm địa điểm trong kho tri thức"
              className="w-full h-9 pl-8 pr-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div className="space-y-1.5 max-h-[540px] overflow-y-auto pr-1">
            {loadingPlaces ? (
              <>
                <SkeletonBlock className="h-14 w-full" />
                <SkeletonBlock className="h-14 w-full" />
                <SkeletonBlock className="h-14 w-full" />
              </>
            ) : (
              filteredPlaces.map((place) => {
                const active = place.id === selectedPlaceId;
                return (
                  <button
                    key={place.id}
                    type="button"
                    onClick={() => setSelectedPlaceId(place.id)}
                    className="w-full text-left px-3 py-2.5 rounded-md cursor-pointer transition-colors"
                    style={{
                      backgroundColor: active ? "var(--tw-accent-tint)" : "transparent",
                      border: active
                        ? "1px solid var(--tw-accent)"
                        : "1px solid transparent",
                    }}
                  >
                    <p
                      className="text-sm truncate"
                      style={{
                        fontWeight: active ? 500 : 400,
                        color: "var(--tw-ink)",
                      }}
                    >
                      {place.name}
                    </p>
                    <p className="mt-0.5 text-[11px] flex items-center gap-1 truncate" style={{ color: "var(--tw-ink-muted)" }}>
                      <MapPin size={11} strokeWidth={1.5} />
                      <span>{place.address || `ID #${place.id}`}</span>
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Right: Place Knowledge Articles + Live Vector Search */}
        <div className="lg:col-span-8 space-y-6">
          {/* Knowledge Articles List */}
          <section
            className="rounded-lg p-5"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <div className="flex flex-wrap items-center justify-between gap-3 pb-4 mb-4" style={{ borderBottom: "1px solid var(--tw-border)" }}>
              <div>
                <h2 className="tw-font-display text-xl" style={{ fontWeight: 500 }}>
                  {selectedPlace ? selectedPlace.name : "Tài liệu địa điểm"}
                </h2>
                <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                  {articles.length} bài viết tri thức đang lưu trên SQL Server & sẵn sàng lập chỉ mục RAG
                </p>
              </div>
              {selectedPlace && (
                <StatusBadge
                  label={`Place #${selectedPlace.id}`}
                  tone="accent"
                />
              )}
            </div>

            {loadingArticles ? (
              <div className="space-y-3">
                <SkeletonBlock className="h-24 w-full" />
                <SkeletonBlock className="h-24 w-full" />
              </div>
            ) : articles.length === 0 ? (
              <EmptyState
                icon={<BookOpen size={20} strokeWidth={1.5} />}
                title="Chưa có tài liệu tri thức cho địa điểm này"
                description="Thêm bài viết giới thiệu lịch sử, ẩm thực, giờ mở cửa hoặc mẹo địa phương để bổ sung ngữ cảnh cho AI."
              />
            ) : (
              <div className="divide-y" style={{ borderColor: "var(--tw-border)" }}>
                {articles.map((article) => (
                  <article key={article.id} className="py-4 first:pt-0 last:pb-0">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h3 className="text-sm" style={{ fontWeight: 500 }}>
                        {article.title}
                      </h3>
                      <span className="text-[11px] tw-font-mono" style={{ color: "var(--tw-ink-muted)" }}>
                        #{article.id} · {formatAdminDateTime(article.created_at)}
                      </span>
                    </div>
                    <p className="mt-2 text-xs sm:text-[13px] leading-relaxed whitespace-pre-line" style={{ color: "var(--tw-ink-secondary)" }}>
                      {article.content}
                    </p>
                    {article.source && (
                      <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]" style={{ color: "var(--tw-ink-muted)" }}>
                        <span className="px-2 py-0.5 rounded" style={{ backgroundColor: "var(--tw-surface-muted)" }}>
                          Nguồn: {article.source}
                        </span>
                      </div>
                    )}
                  </article>
                ))}
              </div>
            )}
          </section>

          {/* Search & Retrieval Verification */}
          <section
            className="rounded-lg p-5"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Database size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
                <h2 className="text-base" style={{ fontWeight: 500 }}>
                  Kiểm thử Search & Retrieval (ChromaDB)
                </h2>
              </div>
              {ragResult && (
                <span className="tw-font-mono tw-tabular text-xs" style={{ color: "var(--tw-accent)" }}>
                  {ragResult.data.results.length} kết quả · {ragResult.latencyMs} ms
                </span>
              )}
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <input
                type="text"
                value={ragQuery}
                onChange={(e) => setRagQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleRunRetrieval();
                }}
                placeholder="Nhập câu hỏi du lịch hoặc tên địa danh..."
                aria-label="Truy vấn kiểm thử tìm kiếm RAG"
                className="flex-1 h-9 px-3 rounded-md text-sm"
                style={{
                  backgroundColor: "var(--tw-surface-muted)",
                  border: "1px solid var(--tw-border)",
                  color: "var(--tw-ink)",
                }}
              />
              <button
                type="button"
                onClick={() => void handleRunRetrieval()}
                disabled={ragLoading || !ragQuery.trim()}
                className="inline-flex items-center justify-center gap-1.5 px-4 h-9 rounded-md text-xs cursor-pointer disabled:opacity-50"
                style={{
                  backgroundColor: "var(--tw-accent)",
                  color: "var(--tw-accent-ink)",
                  fontWeight: 500,
                }}
              >
                <Sparkles size={14} strokeWidth={1.5} />
                {ragLoading ? "Đang truy xuất..." : "Tìm vector khớp"}
              </button>
            </div>

            {ragError && (
              <div className="mt-3">
                <ErrorBanner message={ragError} />
              </div>
            )}

            {ragResult && (
              <div className="mt-4 space-y-2.5">
                {ragResult.data.results.length === 0 ? (
                  <p className="text-xs py-4 text-center" style={{ color: "var(--tw-ink-muted)" }}>
                    Không tìm thấy vector chunk phù hợp trong ChromaDB.
                  </p>
                ) : (
                  ragResult.data.results.map((r, i) => (
                    <div
                      key={`${r.metadata.knowledge_id ?? "k"}-${i}`}
                      className="p-3 rounded-md"
                      style={{
                        backgroundColor: "var(--tw-bg)",
                        border: "1px solid var(--tw-border)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2 text-xs mb-1">
                        <span style={{ fontWeight: 500 }}>
                          {r.metadata.place_name || r.metadata.title || `Chunk #${i + 1}`}
                        </span>
                        <span className="tw-font-mono tw-tabular" style={{ color: "var(--tw-accent)" }}>
                          score {r.score.toFixed(4)}
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed" style={{ color: "var(--tw-ink-secondary)" }}>
                        {r.content}
                      </p>
                    </div>
                  ))
                )}
              </div>
            )}
          </section>
        </div>
      </div>

      <DataSlotNotice
        title="Upload tệp tài liệu hàng loạt & Hàng đợi Re-index Vector"
        detail="Backend hiện hỗ trợ thêm bài viết tri thức theo địa điểm (`POST /api/v1/places/{place_id}/knowledge`) và truy xuất vector (`POST /api/v1/rag/search`). Khi backend bổ sung endpoint upload tệp PDF/Markdown và thống kê tổng số vector trong ChromaDB collection, màn hình sẽ nối trực tiếp tại đây."
      />

      <AdminModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={`Thêm tri thức cho ${selectedPlace?.name ?? "địa điểm"}`}
      >
        <form onSubmit={(e) => void handleCreateArticle(e)} className="space-y-4">
          {saveError && <ErrorBanner message={saveError} />}

          <div>
            <label htmlFor="tw-kb-title" className="block text-xs mb-1" style={{ fontWeight: 500 }}>
              Tiêu đề bài viết
            </label>
            <input
              id="tw-kb-title"
              required
              type="text"
              value={form.title}
              onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              placeholder="Ví dụ: Kinh nghiệm tham quan & giờ mở cửa mới nhất"
              className="w-full h-9 px-3 rounded-md text-sm"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div>
            <label htmlFor="tw-kb-content" className="block text-xs mb-1" style={{ fontWeight: 500 }}>
              Nội dung chi tiết
            </label>
            <textarea
              id="tw-kb-content"
              required
              rows={5}
              value={form.content}
              onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
              placeholder="Nhập thông tin xác thực về lịch sử, giá vé, lưu ý di chuyển..."
              className="w-full p-3 rounded-md text-sm"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div>
            <label htmlFor="tw-kb-source" className="block text-xs mb-1" style={{ fontWeight: 500 }}>
              Nguồn trích dẫn
            </label>
            <input
              id="tw-kb-source"
              type="text"
              value={form.source}
              onChange={(e) => setForm((f) => ({ ...f, source: e.target.value }))}
              className="w-full h-9 px-3 rounded-md text-sm"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="px-4 py-2 rounded-md text-xs cursor-pointer"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                color: "var(--tw-ink)",
              }}
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-md text-xs cursor-pointer disabled:opacity-50"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              {saving ? "Đang lưu..." : "Lưu bài tri thức"}
            </button>
          </div>
        </form>
      </AdminModal>
    </div>
  );
}
