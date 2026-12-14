"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  BookOpen,
  Image as ImageIcon,
  LayoutGrid,
  List,
  Map as MapIcon,
  MapPin,
  Plus,
  Search,
  Star,
} from "lucide-react";
import {
  AdminModal,
  AdminPageHeader,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  SlideOverDrawer,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";
import { AdminMapCanvas } from "@/components/admin/AdminMapCanvas";
import {
  adminService,
  formatAdminDate,
  resolveAdminImageUrl,
} from "@/services/admin.service";
import type {
  AdminCategory,
  AdminKnowledgeArticle,
  AdminPlace,
  AdminPlaceCreate,
} from "@/types/admin";
import type { MapPlace } from "@/components/map/TravelMap";

type ViewMode = "table" | "gallery" | "map";

function DestinationsWorkspace() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") || "";
  const initialCategory = searchParams.get("category") || "ALL";

  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<ViewMode>("table");
  const [searchQuery, setSearchQuery] = useState(initialQuery);
  const [categoryFilter, setCategoryFilter] = useState<string>(initialCategory);
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "DELETED">("ACTIVE");

  // Detail Drawer
  const [detailPlace, setDetailPlace] = useState<AdminPlace | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailKnowledge, setDetailKnowledge] = useState<AdminKnowledgeArticle[]>([]);
  const [newImageUrl, setNewImageUrl] = useState("");
  const [newImageDesc, setNewImageDesc] = useState("");
  const [imageSubmitting, setImageSubmitting] = useState(false);
  const [imageFeedback, setImageFeedback] = useState<string | null>(null);

  // Add Modal
  const [addOpen, setAddOpen] = useState(false);
  const [formState, setFormState] = useState<AdminPlaceCreate>({
    name: "",
    description: "",
    address: "",
    latitude: undefined,
    longitude: undefined,
    category_id: undefined,
  });
  const [initialPhotoUrl, setInitialPhotoUrl] = useState("");
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [placesData, catsData] = await Promise.all([
        adminService.listPlaces(null, 0, 200),
        adminService.listCategories(),
      ]);
      setPlaces(placesData);
      setCategories(catsData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách điểm đến");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadAll();
    });
    return () => {
      active = false;
    };
  }, [loadAll]);

  const categoryMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const c of categories) map.set(c.id, c.name);
    return map;
  }, [categories]);

  const filteredPlaces = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return places.filter((p) => {
      if (statusFilter === "ACTIVE" && p.is_deleted) return false;
      if (statusFilter === "DELETED" && !p.is_deleted) return false;
      if (categoryFilter !== "ALL" && String(p.category_id) !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      return (
        p.name.toLowerCase().includes(q) ||
        (p.address ?? "").toLowerCase().includes(q) ||
        (p.description ?? "").toLowerCase().includes(q)
      );
    });
  }, [places, searchQuery, categoryFilter, statusFilter]);

  const mapPlaces = useMemo<MapPlace[]>(() => {
    return filteredPlaces
      .filter((p) => p.latitude != null && p.longitude != null)
      .map((p) => ({
        id: p.id,
        name: p.name,
        description: p.description,
        address: p.address,
        latitude: p.latitude,
        longitude: p.longitude,
        category_id: p.category_id,
        category_name: p.category_id ? categoryMap.get(p.category_id) : null,
        rating_avg: p.rating_avg,
        review_count: p.review_count,
        image_url:
          resolveAdminImageUrl(
            p.images?.find((img) => img.is_primary)?.url ?? p.images?.[0]?.url
          ) ?? undefined,
      }));
  }, [filteredPlaces, categoryMap]);

  const openDetail = async (place: AdminPlace) => {
    setDetailPlace(place);
    setImageFeedback(null);
    setDetailLoading(true);
    try {
      const [full, kb] = await Promise.all([
        adminService.getPlace(place.id),
        adminService.getPlaceKnowledge(place.id).catch(() => []),
      ]);
      setDetailPlace(full);
      setDetailKnowledge(kb);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleAddImage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detailPlace || !newImageUrl.trim()) return;
    setImageSubmitting(true);
    setImageFeedback(null);
    try {
      await adminService.addPlaceImage(detailPlace.id, {
        url: newImageUrl.trim(),
        description: newImageDesc.trim() || null,
        is_primary: (detailPlace.images?.length ?? 0) === 0,
      });
      const updated = await adminService.getPlace(detailPlace.id);
      setDetailPlace(updated);
      setPlaces((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setNewImageUrl("");
      setNewImageDesc("");
      setImageFeedback("Đã thêm ảnh địa điểm thành công");
    } catch (err) {
      setImageFeedback(
        err instanceof Error ? err.message : "Không thể thêm ảnh (cần đăng nhập)"
      );
    } finally {
      setImageSubmitting(false);
    }
  };

  const handleCreatePlace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formState.name.trim()) return;
    setCreateSubmitting(true);
    setCreateError(null);
    try {
      const created = await adminService.createPlace({
        ...formState,
        name: formState.name.trim(),
        description: formState.description?.trim() || null,
        address: formState.address?.trim() || null,
      });
      if (initialPhotoUrl.trim()) {
        try {
          await adminService.addPlaceImage(created.id, {
            url: initialPhotoUrl.trim(),
            description: created.name,
            is_primary: true,
          });
        } catch {
          // Non-fatal if image attach fails
        }
      }
      setAddOpen(false);
      setFormState({
        name: "",
        description: "",
        address: "",
        latitude: undefined,
        longitude: undefined,
        category_id: undefined,
      });
      setInitialPhotoUrl("");
      await loadAll();
    } catch (err) {
      setCreateError(
        err instanceof Error ? err.message : "Không thể tạo địa điểm mới (cần đăng nhập)"
      );
    } finally {
      setCreateSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Quản lý Điểm đến"
        subtitle="Danh mục địa danh thực tế phục vụ tra cứu bản đồ, gợi ý lịch trình và lập chỉ mục tri thức"
        actions={
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            className="h-9 px-3.5 rounded-md inline-flex items-center gap-2 text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-accent)",
              color: "var(--tw-accent-ink)",
              fontWeight: 500,
            }}
          >
            <Plus size={15} strokeWidth={1.6} />
            <span>Thêm địa điểm</span>
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadAll} />}

      {/* Filter & View Switcher Toolbar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 flex-1">
          <div className="relative flex-1 min-w-[210px] max-w-sm">
            <Search
              size={15}
              strokeWidth={1.5}
              className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              style={{ color: "var(--tw-ink-muted)" }}
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm tên, địa chỉ, mô tả"
              aria-label="Tìm kiếm điểm đến"
              className="h-9 w-full pl-9 pr-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Lọc theo danh mục"
            className="h-9 px-3 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
            }}
          >
            <option value="ALL">Tất cả danh mục</option>
            {categories.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as "ALL" | "ACTIVE" | "DELETED")
            }
            aria-label="Lọc theo trạng thái"
            className="h-9 px-3 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
            }}
          >
            <option value="ACTIVE">Đang hoạt động</option>
            <option value="ALL">Tất cả trạng thái</option>
            <option value="DELETED">Đã ẩn</option>
          </select>
        </div>

        <div className="flex items-center justify-between sm:justify-end gap-3">
          <span className="tw-tabular tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
            {filteredPlaces.length} điểm đến
          </span>
          <div
            className="inline-flex p-0.5 rounded-md"
            style={{
              backgroundColor: "var(--tw-surface-muted)",
              border: "1px solid var(--tw-border)",
            }}
          >
            {[
              { id: "table" as const, label: "Bảng", icon: List },
              { id: "gallery" as const, label: "Thư viện", icon: LayoutGrid },
              { id: "map" as const, label: "Bản đồ", icon: MapIcon },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = viewMode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setViewMode(tab.id)}
                  className="h-8 px-2.5 rounded inline-flex items-center gap-1.5 text-xs cursor-pointer"
                  style={{
                    backgroundColor: active ? "var(--tw-surface)" : "transparent",
                    color: active ? "var(--tw-ink)" : "var(--tw-ink-muted)",
                    fontWeight: active ? 500 : 400,
                    boxShadow: active ? "var(--tw-shadow-sm)" : "none",
                  }}
                >
                  <Icon size={14} strokeWidth={1.5} />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Main Content */}
      {loading ? (
        <div className="space-y-3">
          <SkeletonBlock className="h-14 w-full" />
          <SkeletonBlock className="h-64 w-full" />
        </div>
      ) : filteredPlaces.length === 0 ? (
        <EmptyState
          icon={<MapPin size={20} strokeWidth={1.5} />}
          title="Không tìm thấy điểm đến phù hợp"
          description="Thử thay đổi từ khóa tìm kiếm, chọn danh mục khác hoặc thêm điểm đến mới vào hệ thống."
        />
      ) : viewMode === "table" ? (
        <div
          className="rounded-lg overflow-hidden"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="overflow-x-auto">
            <table className="tw-table">
              <thead>
                <tr>
                  <th>Địa điểm</th>
                  <th>Danh mục</th>
                  <th className="hidden md:table-cell">Địa chỉ</th>
                  <th>Đánh giá</th>
                  <th className="hidden sm:table-cell">Tọa độ</th>
                  <th>Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                {filteredPlaces.map((place) => {
                  const thumbUrl = resolveAdminImageUrl(
                    place.images?.find((img) => img.is_primary)?.url ??
                      place.images?.[0]?.url
                  );
                  return (
                    <tr
                      key={place.id}
                      onClick={() => openDetail(place)}
                      className="cursor-pointer"
                    >
                      <td>
                        <div className="flex items-center gap-3 min-w-[200px]">
                          <div
                            className="w-12 h-9 rounded overflow-hidden shrink-0 flex items-center justify-center"
                            style={{ backgroundColor: "var(--tw-surface-muted)" }}
                          >
                            {thumbUrl ? (
                              <>
                                {/* eslint-disable-next-line @next/next/no-img-element */}
                                <img
                                  src={thumbUrl}
                                  alt={place.name}
                                  className="w-full h-full object-cover"
                                />
                              </>
                            ) : (
                              <ImageIcon
                                size={15}
                                strokeWidth={1.5}
                                style={{ color: "var(--tw-ink-muted)" }}
                              />
                            )}
                          </div>
                          <div className="min-w-0">
                            <p
                              className="truncate max-w-[240px]"
                              style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                            >
                              {place.name}
                            </p>
                            <p
                              className="tw-tabular tw-font-mono text-[11px]"
                              style={{ color: "var(--tw-ink-muted)" }}
                            >
                              ID {place.id} · {place.images?.length ?? 0} ảnh
                            </p>
                          </div>
                        </div>
                      </td>
                      <td>
                        <span className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                          {place.category_id
                            ? categoryMap.get(place.category_id) || `#${place.category_id}`
                            : "Chưa phân loại"}
                        </span>
                      </td>
                      <td className="hidden md:table-cell">
                        <span
                          className="text-xs block max-w-[260px] truncate"
                          style={{ color: "var(--tw-ink-secondary)" }}
                        >
                          {place.address || "Chưa cập nhật"}
                        </span>
                      </td>
                      <td>
                        <div className="flex items-center gap-1.5 tw-tabular text-xs">
                          <Star
                            size={13}
                            strokeWidth={1.5}
                            style={{ color: "var(--tw-gold)" }}
                          />
                          <span style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                            {(place.rating_avg ?? 0).toFixed(1)}
                          </span>
                          <span style={{ color: "var(--tw-ink-muted)" }}>
                            ({place.review_count ?? 0})
                          </span>
                        </div>
                      </td>
                      <td className="hidden sm:table-cell">
                        <span
                          className="tw-tabular tw-font-mono text-[11px]"
                          style={{ color: "var(--tw-ink-muted)" }}
                        >
                          {place.latitude != null && place.longitude != null
                            ? `${place.latitude.toFixed(4)}, ${place.longitude.toFixed(4)}`
                            : "Thiếu tọa độ"}
                        </span>
                      </td>
                      <td>
                        <StatusBadge
                          label={place.is_deleted ? "Đã ẩn" : "Hoạt động"}
                          tone={place.is_deleted ? "danger" : "success"}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : viewMode === "gallery" ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredPlaces.map((place) => {
            const heroUrl = resolveAdminImageUrl(
              place.images?.find((img) => img.is_primary)?.url ??
                place.images?.[0]?.url
            );
            return (
              <button
                key={place.id}
                type="button"
                onClick={() => openDetail(place)}
                className="tw-photo-frame text-left rounded-lg overflow-hidden cursor-pointer flex flex-col min-w-0"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                }}
              >
                <div
                  className="aspect-[4/3] w-full overflow-hidden flex items-center justify-center"
                  style={{ backgroundColor: "var(--tw-surface-muted)" }}
                >
                  {heroUrl ? (
                    <>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={heroUrl}
                        alt={place.name}
                        className="w-full h-full object-cover"
                      />
                    </>
                  ) : (
                    <ImageIcon
                      size={24}
                      strokeWidth={1.5}
                      style={{ color: "var(--tw-ink-muted)" }}
                    />
                  )}
                </div>
                <div className="p-4 flex-1 flex flex-col justify-between gap-2 w-full">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3
                        className="tw-font-display text-lg leading-snug line-clamp-1"
                        style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                      >
                        {place.name}
                      </h3>
                      <span
                        className="tw-tabular tw-font-mono text-xs shrink-0"
                        style={{ color: "var(--tw-gold)" }}
                      >
                        {(place.rating_avg ?? 0).toFixed(1)}
                      </span>
                    </div>
                    <p
                      className="text-xs mt-1 line-clamp-1"
                      style={{ color: "var(--tw-ink-muted)" }}
                    >
                      {place.address || "Chưa cập nhật địa chỉ"}
                    </p>
                  </div>
                  <div
                    className="pt-2.5 flex items-center justify-between text-[11px]"
                    style={{
                      borderTop: "1px solid var(--tw-border)",
                      color: "var(--tw-ink-secondary)",
                    }}
                  >
                    <span>
                      {place.category_id
                        ? categoryMap.get(place.category_id)
                        : "Chưa phân loại"}
                    </span>
                    <span className="tw-tabular tw-font-mono">
                      {place.review_count ?? 0} đánh giá
                    </span>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      ) : (
        <div
          className="rounded-lg overflow-hidden grid grid-cols-1 lg:grid-cols-12"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="lg:col-span-8 h-[460px] lg:h-[560px]">
            <AdminMapCanvas
              places={mapPlaces}
              selectedPlaceId={detailPlace?.id ?? null}
              onPlaceSelect={(mp) => {
                const found = places.find((p) => p.id === Number(mp.id));
                if (found) openDetail(found);
              }}
              height="100%"
              defaultToUserLocation={false}
            />
          </div>
          <div
            className="lg:col-span-4 h-[320px] lg:h-[560px] overflow-y-auto divide-y"
            style={{
              borderLeft: "1px solid var(--tw-border)",
              borderColor: "var(--tw-border)",
            }}
          >
            {filteredPlaces.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => openDetail(p)}
                className="w-full text-left px-4 py-3 cursor-pointer flex items-start justify-between gap-3"
                style={{
                  backgroundColor:
                    detailPlace?.id === p.id ? "var(--tw-surface-muted)" : "transparent",
                }}
              >
                <div className="min-w-0">
                  <p
                    className="text-xs truncate"
                    style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                  >
                    {p.name}
                  </p>
                  <p
                    className="text-[11px] truncate mt-0.5"
                    style={{ color: "var(--tw-ink-muted)" }}
                  >
                    {p.address || "Chưa có địa chỉ"}
                  </p>
                </div>
                <span
                  className="tw-tabular tw-font-mono text-[11px] shrink-0"
                  style={{ color: "var(--tw-ink-secondary)" }}
                >
                  {(p.rating_avg ?? 0).toFixed(1)}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Destination Detail Drawer */}
      <SlideOverDrawer
        open={detailPlace !== null}
        title={detailPlace?.name || "Chi tiết địa điểm"}
        subtitle={
          detailPlace
            ? `ID ${detailPlace.id} · Cập nhật ${formatAdminDate(detailPlace.updated_at)}`
            : undefined
        }
        onClose={() => setDetailPlace(null)}
      >
        {detailPlace && (
          <div className="space-y-6">
            {/* Image Gallery */}
            {detailPlace.images && detailPlace.images.length > 0 && (
              <div className="grid grid-cols-2 gap-2.5">
                {detailPlace.images.map((img) => {
                  const url = resolveAdminImageUrl(img.url);
                  if (!url) return null;
                  return (
                    <div
                      key={img.id}
                      className="aspect-[16/10] rounded-md overflow-hidden"
                      style={{ backgroundColor: "var(--tw-surface-muted)" }}
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={url}
                        alt={img.description || detailPlace.name}
                        className="w-full h-full object-cover"
                      />
                    </div>
                  );
                })}
              </div>
            )}

            <dl className="grid grid-cols-2 gap-4 text-xs">
              <div>
                <dt style={{ color: "var(--tw-ink-muted)" }}>Danh mục</dt>
                <dd className="mt-0.5" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                  {detailPlace.category_id
                    ? categoryMap.get(detailPlace.category_id)
                    : "Chưa phân loại"}
                </dd>
              </div>
              <div>
                <dt style={{ color: "var(--tw-ink-muted)" }}>Đánh giá trung bình</dt>
                <dd className="mt-0.5 tw-tabular" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                  {(detailPlace.rating_avg ?? 0).toFixed(1)} sao ({detailPlace.review_count ?? 0} lượt)
                </dd>
              </div>
              <div className="col-span-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Địa chỉ</dt>
                <dd className="mt-0.5" style={{ color: "var(--tw-ink)" }}>
                  {detailPlace.address || "Chưa cập nhật"}
                </dd>
              </div>
              <div className="col-span-2">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Mô tả</dt>
                <dd className="mt-0.5 leading-relaxed" style={{ color: "var(--tw-ink-secondary)" }}>
                  {detailPlace.description || "Chưa có mô tả chi tiết"}
                </dd>
              </div>
            </dl>

            {/* Add Image Form */}
            <form
              onSubmit={handleAddImage}
              className="pt-4 space-y-3"
              style={{ borderTop: "1px solid var(--tw-border)" }}
            >
              <p className="text-xs" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                Thêm hình ảnh địa điểm
              </p>
              <input
                type="url"
                required
                value={newImageUrl}
                onChange={(e) => setNewImageUrl(e.target.value)}
                placeholder="https://..."
                aria-label="URL hình ảnh"
                className="w-full h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              />
              <input
                type="text"
                value={newImageDesc}
                onChange={(e) => setNewImageDesc(e.target.value)}
                placeholder="Chú thích ngắn (không bắt buộc)"
                aria-label="Chú thích hình ảnh"
                className="w-full h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              />
              {imageFeedback && (
                <p className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                  {imageFeedback}
                </p>
              )}
              <button
                type="submit"
                disabled={imageSubmitting}
                className="h-8 px-3 rounded-md text-xs cursor-pointer disabled:opacity-55"
                style={{
                  backgroundColor: "var(--tw-accent)",
                  color: "var(--tw-accent-ink)",
                  fontWeight: 500,
                }}
              >
                {imageSubmitting ? "Đang lưu..." : "Lưu hình ảnh"}
              </button>
            </form>

            {/* Knowledge Articles Linked */}
            <div className="pt-4 space-y-2.5" style={{ borderTop: "1px solid var(--tw-border)" }}>
              <div className="flex items-center gap-2">
                <BookOpen size={15} strokeWidth={1.5} style={{ color: "var(--tw-ink-muted)" }} />
                <p className="text-xs" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                  Bài viết tri thức RAG ({detailKnowledge.length})
                </p>
              </div>
              {detailLoading ? (
                <SkeletonBlock className="h-16 w-full" />
              ) : detailKnowledge.length === 0 ? (
                <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                  Địa điểm này chưa có bài viết tri thức nào
                </p>
              ) : (
                <ul className="space-y-2">
                  {detailKnowledge.map((kb) => (
                    <li
                      key={kb.id}
                      className="p-3 rounded-md text-xs"
                      style={{ backgroundColor: "var(--tw-surface-muted)" }}
                    >
                      <p style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                        {kb.title || `Tài liệu #${kb.id}`}
                      </p>
                      <p
                        className="mt-1 line-clamp-3 leading-relaxed"
                        style={{ color: "var(--tw-ink-secondary)" }}
                      >
                        {kb.content}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </SlideOverDrawer>

      {/* Add Place Modal */}
      <AdminModal
        open={addOpen}
        title="Thêm địa điểm mới"
        onClose={() => setAddOpen(false)}
      >
        <form onSubmit={handleCreatePlace} className="space-y-3.5">
          {createError && (
            <div
              className="px-3 py-2 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-danger-tint)",
                color: "var(--tw-danger)",
              }}
            >
              {createError}
            </div>
          )}
          <div>
            <label
              htmlFor="place-name"
              className="block text-xs mb-1"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Tên địa điểm
            </label>
            <input
              id="place-name"
              type="text"
              required
              value={formState.name}
              onChange={(e) => setFormState({ ...formState, name: e.target.value })}
              placeholder="Ví dụ: Cầu Vàng Bà Nà Hills"
              className="w-full h-9 px-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="place-cat"
                className="block text-xs mb-1"
                style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
              >
                Danh mục
              </label>
              <select
                id="place-cat"
                value={formState.category_id ?? ""}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    category_id: e.target.value ? Number(e.target.value) : undefined,
                  })
                }
                className="w-full h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              >
                <option value="">Chọn danh mục</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label
                htmlFor="place-addr"
                className="block text-xs mb-1"
                style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
              >
                Địa chỉ
              </label>
              <input
                id="place-addr"
                type="text"
                value={formState.address ?? ""}
                onChange={(e) => setFormState({ ...formState, address: e.target.value })}
                placeholder="Quận Sơn Trà, Đà Nẵng"
                className="w-full h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="place-lat"
                className="block text-xs mb-1"
                style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
              >
                Vĩ độ (Latitude)
              </label>
              <input
                id="place-lat"
                type="number"
                step="any"
                value={formState.latitude ?? ""}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    latitude: e.target.value ? Number(e.target.value) : undefined,
                  })
                }
                placeholder="16.0611"
                className="w-full h-9 px-3 rounded-md text-xs tw-tabular"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              />
            </div>
            <div>
              <label
                htmlFor="place-lng"
                className="block text-xs mb-1"
                style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
              >
                Kinh độ (Longitude)
              </label>
              <input
                id="place-lng"
                type="number"
                step="any"
                value={formState.longitude ?? ""}
                onChange={(e) =>
                  setFormState({
                    ...formState,
                    longitude: e.target.value ? Number(e.target.value) : undefined,
                  })
                }
                placeholder="108.2275"
                className="w-full h-9 px-3 rounded-md text-xs tw-tabular"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="place-photo"
              className="block text-xs mb-1"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              URL ảnh đại diện (tùy chọn)
            </label>
            <input
              id="place-photo"
              type="url"
              value={initialPhotoUrl}
              onChange={(e) => setInitialPhotoUrl(e.target.value)}
              placeholder="https://..."
              className="w-full h-9 px-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div>
            <label
              htmlFor="place-desc"
              className="block text-xs mb-1"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Mô tả
            </label>
            <textarea
              id="place-desc"
              rows={3}
              value={formState.description ?? ""}
              onChange={(e) =>
                setFormState({ ...formState, description: e.target.value })
              }
              placeholder="Thông tin tổng quan về điểm đến..."
              className="w-full p-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setAddOpen(false)}
              className="h-9 px-4 rounded-md text-xs cursor-pointer"
              style={{
                backgroundColor: "var(--tw-surface-muted)",
                color: "var(--tw-ink-secondary)",
              }}
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={createSubmitting}
              className="h-9 px-4 rounded-md text-xs cursor-pointer disabled:opacity-55"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              {createSubmitting ? "Đang tạo..." : "Tạo địa điểm"}
            </button>
          </div>
        </form>
      </AdminModal>
    </div>
  );
}

export default function AdminDestinationsPage() {
  return (
    <Suspense fallback={<SkeletonBlock className="h-96 w-full" />}>
      <DestinationsWorkspace />
    </Suspense>
  );
}
