"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { MessageSquareQuote, Reply, Star, Trash2 } from "lucide-react";
import {
  AdminPageHeader,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";
import { HorizontalBarChart } from "@/components/admin/AdminCharts";
import { adminService, formatAdminDateTime } from "@/services/admin.service";
import type { AdminPlace, AdminReview, AdminReviewListResponse } from "@/types/admin";

export default function AdminReviewsPage() {
  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [selectedPlaceId, setSelectedPlaceId] = useState<number | null>(null);
  const [ratingFilter, setRatingFilter] = useState<number | null>(null);
  const [sortBy, setSortBy] = useState<
    "newest" | "helpful" | "rating_high" | "rating_low"
  >("newest");

  const [reviewData, setReviewData] = useState<AdminReviewListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [reviewsLoading, setReviewsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [replyTargetId, setReplyTargetId] = useState<number | null>(null);
  const [replyText, setReplyText] = useState("");
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadReviews = useCallback(
    async (placeId: number, rating: number | null, sort: typeof sortBy) => {
      setReviewsLoading(true);
      setActionMsg(null);
      try {
        const res = await adminService.listPlaceReviews(placeId, {
          rating,
          sortBy: sort,
          limit: 50,
        });
        setReviewData(res);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Không thể tải danh sách đánh giá"
        );
      } finally {
        setReviewsLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    let active = true;
    adminService
      .listPlaces(null, 0, 200)
      .then((list) => {
        if (!active) return;
        setPlaces(list);
        const preferred =
          list.find((p) => (p.review_count ?? 0) > 0) ?? list[0] ?? null;
        if (preferred) {
          setSelectedPlaceId(preferred.id);
          loadReviews(preferred.id, ratingFilter, sortBy);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Không thể tải địa điểm");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadReviews, ratingFilter, sortBy]);

  const handlePlaceChange = (placeId: number) => {
    setSelectedPlaceId(placeId);
    loadReviews(placeId, ratingFilter, sortBy);
  };

  const distributionChart = useMemo(() => {
    if (!reviewData) return [];
    return [5, 4, 3, 2, 1].map((star) => ({
      label: `${star} sao`,
      value: reviewData.rating_breakdown?.[String(star)] ?? 0,
    }));
  }, [reviewData]);

  const handleReplySubmit = async (e: React.FormEvent, reviewId: number) => {
    e.preventDefault();
    if (!replyText.trim()) return;
    setActionMsg(null);
    try {
      const updated = await adminService.replyReview(reviewId, replyText.trim());
      setReviewData((prev) =>
        prev
          ? {
              ...prev,
              items: (prev.items ?? []).map((r) => (r.id === updated.id ? updated : r)),
            }
          : prev
      );
      setReplyTargetId(null);
      setReplyText("");
      setActionMsg("Đã gửi phản hồi quản trị viên");
    } catch (err) {
      setActionMsg(
        err instanceof Error
          ? err.message
          : "Không thể phản hồi đánh giá (yêu cầu quyền ADMIN)"
      );
    }
  };

  const handleDeleteReview = async (rev: AdminReview) => {
    if (!window.confirm("Xác nhận xóa đánh giá này?")) return;
    setActionMsg(null);
    try {
      await adminService.deleteReview(rev.id);
      if (selectedPlaceId) {
        await loadReviews(selectedPlaceId, ratingFilter, sortBy);
      }
    } catch (err) {
      setActionMsg(err instanceof Error ? err.message : "Không thể xóa đánh giá");
    }
  };

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Kiểm duyệt Đánh giá"
        subtitle="Theo dõi phân bổ điểm đánh giá, phản hồi từ du khách và xử lý phản hồi quản trị"
      />

      {error && <ErrorBanner message={error} />}
      {actionMsg && (
        <p className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
          {actionMsg}
        </p>
      )}

      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={selectedPlaceId ?? ""}
          onChange={(e) => handlePlaceChange(Number(e.target.value))}
          aria-label="Chọn địa điểm để xem đánh giá"
          className="h-9 px-3 rounded-md text-xs min-w-[240px]"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border-strong)",
            color: "var(--tw-ink)",
          }}
        >
          {places.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.review_count ?? 0})
            </option>
          ))}
        </select>

        <select
          value={ratingFilter ?? ""}
          onChange={(e) => {
            const val = e.target.value ? Number(e.target.value) : null;
            setRatingFilter(val);
            if (selectedPlaceId) loadReviews(selectedPlaceId, val, sortBy);
          }}
          aria-label="Lọc theo số sao"
          className="h-9 px-3 rounded-md text-xs"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border-strong)",
            color: "var(--tw-ink)",
          }}
        >
          <option value="">Tất cả mức sao</option>
          {[5, 4, 3, 2, 1].map((s) => (
            <option key={s} value={s}>
              {s} sao
            </option>
          ))}
        </select>

        <select
          value={sortBy}
          onChange={(e) => {
            const next = e.target.value as typeof sortBy;
            setSortBy(next);
            if (selectedPlaceId) loadReviews(selectedPlaceId, ratingFilter, next);
          }}
          aria-label="Sắp xếp đánh giá"
          className="h-9 px-3 rounded-md text-xs"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border-strong)",
            color: "var(--tw-ink)",
          }}
        >
          <option value="newest">Mới nhất</option>
          <option value="helpful">Hữu ích nhất</option>
          <option value="rating_high">Điểm cao đến thấp</option>
          <option value="rating_low">Điểm thấp đến cao</option>
        </select>
      </div>

      {loading || reviewsLoading ? (
        <SkeletonBlock className="h-64 w-full" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Summary + Star Distribution */}
          <div
            className="lg:col-span-4 rounded-lg p-5 space-y-4"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <div className="flex items-baseline justify-between">
              <div>
                <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                  Điểm trung bình
                </p>
                <p
                  className="tw-tabular tw-font-display text-4xl mt-1"
                  style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                >
                  {(reviewData?.rating_avg ?? 0).toFixed(1)}
                </p>
              </div>
              <span
                className="tw-tabular tw-font-mono text-xs"
                style={{ color: "var(--tw-ink-muted)" }}
              >
                {reviewData?.total ?? 0} đánh giá
              </span>
            </div>
            <HorizontalBarChart data={distributionChart} unit="lượt" highlightTop={false} />
          </div>

          {/* Review List */}
          <div className="lg:col-span-8 space-y-3">
            {!reviewData?.items || reviewData.items.length === 0 ? (
              <EmptyState
                icon={<MessageSquareQuote size={20} strokeWidth={1.5} />}
                title="Địa điểm này chưa có đánh giá"
                description="Chọn địa điểm khác hoặc điều chỉnh bộ lọc số sao để kiểm duyệt nội dung."
              />
            ) : (
              reviewData.items.map((rev) => (
                <article
                  key={rev.id}
                  className="rounded-lg p-5 space-y-3"
                  style={{
                    backgroundColor: "var(--tw-surface)",
                    border: "1px solid var(--tw-border)",
                  }}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p
                        className="text-sm"
                        style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                      >
                        {rev.user?.full_name || rev.user?.email || `Người dùng #${rev.user_id}`}
                      </p>
                      <p
                        className="text-xs tw-tabular tw-font-mono mt-0.5"
                        style={{ color: "var(--tw-ink-muted)" }}
                      >
                        {formatAdminDateTime(rev.created_at)}
                        {rev.trip_type ? ` · ${rev.trip_type}` : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs tw-tabular"
                        style={{
                          backgroundColor: "var(--tw-gold-tint)",
                          color: "var(--tw-gold)",
                          fontWeight: 500,
                        }}
                      >
                        <Star size={12} strokeWidth={1.6} />
                        <span>{rev.rating}.0</span>
                      </span>
                      <StatusBadge label={`${rev.helpful_count} hữu ích`} />
                    </div>
                  </div>

                  {rev.title && (
                    <p className="text-sm" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                      {rev.title}
                    </p>
                  )}
                  {rev.comment && (
                    <p className="text-sm leading-relaxed" style={{ color: "var(--tw-ink-secondary)" }}>
                      {rev.comment}
                    </p>
                  )}

                  {rev.owner_reply && (
                    <div
                      className="p-3 rounded-md text-xs"
                      style={{
                        backgroundColor: "var(--tw-surface-muted)",
                        borderLeft: "2px solid var(--tw-accent)",
                      }}
                    >
                      <p style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                        Phản hồi quản trị
                      </p>
                      <p className="mt-1" style={{ color: "var(--tw-ink-secondary)" }}>
                        {rev.owner_reply}
                      </p>
                    </div>
                  )}

                  {replyTargetId === rev.id ? (
                    <form
                      onSubmit={(e) => handleReplySubmit(e, rev.id)}
                      className="space-y-2 pt-2"
                    >
                      <textarea
                        rows={2}
                        required
                        value={replyText}
                        onChange={(e) => setReplyText(e.target.value)}
                        placeholder="Nhập phản hồi chính thức..."
                        className="w-full p-2.5 rounded-md text-xs"
                        style={{
                          backgroundColor: "var(--tw-bg)",
                          border: "1px solid var(--tw-border-strong)",
                          color: "var(--tw-ink)",
                        }}
                      />
                      <div className="flex gap-2">
                        <button
                          type="submit"
                          className="h-8 px-3 rounded-md text-xs cursor-pointer"
                          style={{
                            backgroundColor: "var(--tw-accent)",
                            color: "var(--tw-accent-ink)",
                            fontWeight: 500,
                          }}
                        >
                          Gửi phản hồi
                        </button>
                        <button
                          type="button"
                          onClick={() => setReplyTargetId(null)}
                          className="h-8 px-3 rounded-md text-xs cursor-pointer"
                          style={{
                            backgroundColor: "var(--tw-surface-muted)",
                            color: "var(--tw-ink-secondary)",
                          }}
                        >
                          Hủy
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex items-center gap-3 pt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setReplyTargetId(rev.id);
                          setReplyText(rev.owner_reply ?? "");
                        }}
                        className="inline-flex items-center gap-1.5 text-xs cursor-pointer"
                        style={{ fontWeight: 500, color: "var(--tw-accent)" }}
                      >
                        <Reply size={13} strokeWidth={1.5} />
                        <span>{rev.owner_reply ? "Sửa phản hồi" : "Phản hồi"}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteReview(rev)}
                        className="inline-flex items-center gap-1.5 text-xs cursor-pointer"
                        style={{ color: "var(--tw-danger)" }}
                      >
                        <Trash2 size={13} strokeWidth={1.5} />
                        <span>Xóa</span>
                      </button>
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
