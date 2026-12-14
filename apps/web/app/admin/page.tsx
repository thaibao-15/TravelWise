"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Cpu,
  MapPin,
  RefreshCw,
  Route as RouteIcon,
} from "lucide-react";
import {
  AdminPageHeader,
  DataSlotNotice,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";
import {
  HorizontalBarChart,
  TimelineAreaChart,
} from "@/components/admin/AdminCharts";
import { AdminMapCanvas } from "@/components/admin/AdminMapCanvas";
import {
  adminService,
  formatAdminDate,
  resolveAdminImageUrl,
} from "@/services/admin.service";
import { useAuth } from "@/hooks/useAuth";
import type {
  AdminCategory,
  AdminConversation,
  AdminPlace,
  AdminTripSummary,
  AdminUser,
  LiveKitStatus,
  STTStatus,
  TTSStatus,
} from "@/types/admin";
import type { MapPlace } from "@/components/map/TravelMap";

export default function AdminOverviewPage() {
  const { isAuthenticated } = useAuth();

  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [trips, setTrips] = useState<AdminTripSummary[] | null>(null);
  const [tripsTotal, setTripsTotal] = useState<number | null>(null);
  const [conversations, setConversations] = useState<AdminConversation[] | null>(null);
  const [lkStatus, setLkStatus] = useState<LiveKitStatus | null>(null);
  const [ttsStatus, setTtsStatus] = useState<TTSStatus | null>(null);
  const [sttStatus, setSttStatus] = useState<STTStatus | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedMapPlaceId, setSelectedMapPlaceId] = useState<number | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [
        placesRes,
        catsRes,
        lkRes,
        ttsRes,
        sttRes,
        usersRes,
        tripsRes,
        convsRes,
      ] = await Promise.allSettled([
        adminService.listPlaces(null, 0, 200),
        adminService.listCategories(),
        adminService.getLiveKitStatus(),
        adminService.getTTSStatus(),
        adminService.getSTTStatus(),
        isAuthenticated ? adminService.listUsers() : Promise.reject("unauth"),
        isAuthenticated ? adminService.listTrips(0, 50) : Promise.reject("unauth"),
        isAuthenticated ? adminService.listConversations(0, 50) : Promise.reject("unauth"),
      ]);

      if (placesRes.status === "fulfilled") {
        setPlaces(placesRes.value);
      } else if (placesRes.reason instanceof Error) {
        setError(placesRes.reason.message);
      }

      if (catsRes.status === "fulfilled") setCategories(catsRes.value);
      if (lkRes.status === "fulfilled") setLkStatus(lkRes.value);
      if (ttsRes.status === "fulfilled") setTtsStatus(ttsRes.value);
      if (sttRes.status === "fulfilled") setSttStatus(sttRes.value);

      if (usersRes.status === "fulfilled") {
        setUsers(usersRes.value);
      } else {
        setUsers(null);
      }

      if (tripsRes.status === "fulfilled") {
        setTrips(tripsRes.value.items);
        setTripsTotal(tripsRes.value.total);
      } else {
        setTrips(null);
        setTripsTotal(null);
      }

      if (convsRes.status === "fulfilled") {
        setConversations(convsRes.value);
      } else {
        setConversations(null);
      }
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadData();
    });
    return () => {
      active = false;
    };
  }, [loadData]);

  const categoryNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const c of categories) map.set(c.id, c.name);
    return map;
  }, [categories]);

  const mapPlaces = useMemo<MapPlace[]>(() => {
    return places
      .filter((p) => p.latitude != null && p.longitude != null && !p.is_deleted)
      .map((p) => ({
        id: p.id,
        name: p.name,
        description: p.description,
        address: p.address,
        latitude: p.latitude,
        longitude: p.longitude,
        category_id: p.category_id,
        category_name: p.category_id ? categoryNameMap.get(p.category_id) : null,
        rating_avg: p.rating_avg,
        review_count: p.review_count,
        image_url:
          resolveAdminImageUrl(
            p.images?.find((img) => img.is_primary)?.url ?? p.images?.[0]?.url
          ) ?? undefined,
      }));
  }, [places, categoryNameMap]);

  const topDestinations = useMemo(() => {
    return [...places]
      .filter((p) => !p.is_deleted)
      .sort((a, b) => (b.review_count ?? 0) - (a.review_count ?? 0))
      .slice(0, 6)
      .map((p) => ({
        label: p.name,
        value: p.review_count ?? 0,
        secondaryLabel:
          p.rating_avg != null && p.rating_avg > 0
            ? `${p.rating_avg.toFixed(1)} sao`
            : undefined,
      }));
  }, [places]);

  const categoryDistribution = useMemo(() => {
    const counts = new Map<number, number>();
    for (const p of places) {
      if (p.is_deleted || !p.category_id) continue;
      counts.set(p.category_id, (counts.get(p.category_id) ?? 0) + 1);
    }
    return categories
      .map((c) => ({
        label: c.name,
        value: counts.get(c.id) ?? 0,
      }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 6);
  }, [places, categories]);

  const userGrowthPoints = useMemo(() => {
    if (!users || users.length === 0) return [];
    const buckets = new Map<string, number>();
    for (const u of users) {
      if (!u.created_at) continue;
      const dt = new Date(u.created_at);
      if (Number.isNaN(dt.getTime())) continue;
      const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
      buckets.set(key, (buckets.get(key) ?? 0) + 1);
    }
    const sortedKeys = Array.from(buckets.keys()).sort();
    let cumulative = 0;
    return sortedKeys.map((k) => {
      cumulative += buckets.get(k) ?? 0;
      const [y, m] = k.split("-");
      return { label: `${m}/${y.slice(2)}`, value: cumulative };
    });
  }, [users]);

  const activeUsersCount = useMemo(
    () => (users ? users.filter((u) => u.is_active).length : null),
    [users]
  );

  const selectedPlace = useMemo(
    () => places.find((p) => p.id === selectedMapPlaceId) ?? null,
    [places, selectedMapPlaceId]
  );

  return (
    <div className="space-y-8">
      <AdminPageHeader
        title="Travel Intelligence Control Center"
        subtitle="Giám sát dữ liệu địa điểm, hành trình du khách và trạng thái hạ tầng AI theo thời gian thực"
        actions={
          <button
            type="button"
            onClick={loadData}
            disabled={loading}
            className="h-9 px-3.5 rounded-md inline-flex items-center gap-2 text-xs cursor-pointer disabled:opacity-55"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
              fontWeight: 500,
            }}
          >
            <RefreshCw size={14} strokeWidth={1.5} className={loading ? "animate-spin" : ""} />
            <span>Làm mới dữ liệu</span>
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {/* Asymmetric Primary Workspace: Editorial Atlas + Vertical Metrics Ledger */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Left 8 Columns: Real Interactive Map */}
        <div
          className="lg:col-span-8 rounded-lg overflow-hidden flex flex-col min-w-0"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div
            className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-2"
            style={{ borderBottom: "1px solid var(--tw-border)" }}
          >
            <div className="min-w-0">
              <h2
                className="tw-font-display text-lg"
                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
              >
                Bản đồ tri thức điểm đến
              </h2>
              <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                <span className="tw-tabular tw-font-mono">{mapPlaces.length}</span> điểm đến đã định vị tọa độ trên hệ thống
              </p>
            </div>
            <Link
              href="/admin/destinations"
              className="inline-flex items-center gap-1.5 text-xs"
              style={{ fontWeight: 500, color: "var(--tw-accent)" }}
            >
              <span>Quản lý điểm đến</span>
              <ArrowRight size={14} strokeWidth={1.5} />
            </Link>
          </div>

          <div className="relative h-[340px] sm:h-[400px] w-full">
            {loading && places.length === 0 ? (
              <SkeletonBlock className="h-full w-full rounded-none" />
            ) : (
              <AdminMapCanvas
                places={mapPlaces}
                selectedPlaceId={selectedMapPlaceId}
                onPlaceSelect={(p) => setSelectedMapPlaceId(Number(p.id))}
                height="100%"
                defaultToUserLocation={false}
              />
            )}

            {selectedPlace && (
              <div
                className="absolute bottom-3 left-3 right-3 sm:right-auto sm:max-w-xs rounded-md px-3.5 py-2.5 z-10"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border-strong)",
                  boxShadow: "var(--tw-shadow-md)",
                }}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p
                      className="text-xs truncate"
                      style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                    >
                      {selectedPlace.name}
                    </p>
                    <p
                      className="text-[11px] truncate mt-0.5"
                      style={{ color: "var(--tw-ink-muted)" }}
                    >
                      {selectedPlace.address || "Chưa cập nhật địa chỉ"}
                    </p>
                  </div>
                  <Link
                    href={`/admin/destinations?q=${encodeURIComponent(selectedPlace.name)}`}
                    className="text-[11px] shrink-0"
                    style={{ fontWeight: 500, color: "var(--tw-accent)" }}
                  >
                    Chi tiết
                  </Link>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right 4 Columns: Vertical Intelligence Ledger & AI Bay */}
        <div className="lg:col-span-4 flex flex-col gap-5 min-w-0">
          <div
            className="rounded-lg p-5 flex-1"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <h2
              className="tw-font-display text-lg mb-4"
              style={{ fontWeight: 500, color: "var(--tw-ink)" }}
            >
              Chỉ số vận hành thực tế
            </h2>
            <dl className="divide-y" style={{ borderColor: "var(--tw-border)" }}>
              {[
                {
                  label: "Điểm đến đã lập chỉ mục",
                  value: places.length.toLocaleString("vi-VN"),
                  sub: `${categories.length} danh mục du lịch`,
                },
                {
                  label: "Tổng người dùng",
                  value: users !== null ? users.length.toLocaleString("vi-VN") : "Cần đăng nhập",
                  sub:
                    activeUsersCount !== null
                      ? `${activeUsersCount.toLocaleString("vi-VN")} tài khoản đang hoạt động`
                      : "Đăng nhập ADMIN để xem",
                },
                {
                  label: "Tổng lịch trình đã lưu",
                  value:
                    tripsTotal !== null ? tripsTotal.toLocaleString("vi-VN") : "Cần đăng nhập",
                  sub: "Quản lý theo dòng thời gian",
                },
                {
                  label: "Hội thoại AI gần đây",
                  value:
                    conversations !== null
                      ? conversations.length.toLocaleString("vi-VN")
                      : "Cần đăng nhập",
                  sub: "Phiên trò chuyện của tài khoản hiện tại",
                },
              ].map((row) => (
                <div
                  key={row.label}
                  className="py-3 first:pt-0 last:pb-0 flex items-baseline justify-between gap-3"
                  style={{ borderColor: "var(--tw-border)" }}
                >
                  <div className="min-w-0">
                    <dt className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                      {row.label}
                    </dt>
                    <p className="text-[11px] mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                      {row.sub}
                    </p>
                  </div>
                  <dd
                    className="tw-tabular tw-font-display text-xl shrink-0"
                    style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                  >
                    {row.value}
                  </dd>
                </div>
              ))}
            </dl>
          </div>

          {/* Midnight Navy AI Infrastructure Strip */}
          <div
            className="rounded-lg p-5"
            style={{
              backgroundColor: "var(--tw-surface-ai)",
              color: "var(--tw-ai-ink)",
            }}
          >
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs" style={{ fontWeight: 500, color: "var(--tw-ai-ink)" }}>
                Hạ tầng Voice &amp; AI
              </span>
              <Link
                href="/admin/voice"
                className="text-xs inline-flex items-center gap-1"
                style={{ color: "var(--tw-gold)" }}
              >
                <span>Voice Studio</span>
                <ArrowRight size={13} strokeWidth={1.5} />
              </Link>
            </div>

            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--tw-ai-ink-muted)" }}>LiveKit WebRTC</span>
                <StatusBadge
                  label={
                    lkStatus?.is_configured
                      ? `Sẵn sàng (${lkStatus.agent_name})`
                      : "Chưa cấu hình"
                  }
                  tone={lkStatus?.is_configured ? "success" : "warning"}
                />
              </div>
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--tw-ai-ink-muted)" }}>Blaze TTS</span>
                <StatusBadge
                  label={
                    ttsStatus?.is_configured ? ttsStatus.speaker_id : "Chưa cấu hình"
                  }
                  tone={ttsStatus?.is_configured ? "success" : "warning"}
                />
              </div>
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--tw-ai-ink-muted)" }}>Blaze STT</span>
                <StatusBadge
                  label={sttStatus?.is_configured ? sttStatus.model : "Chưa cấu hình"}
                  tone={sttStatus?.is_configured ? "success" : "warning"}
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Secondary Row: Analytics Visualizations */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div
          className="lg:col-span-6 rounded-lg p-5 min-w-0"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3
                className="tw-font-display text-lg"
                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
              >
                Điểm đến có nhiều đánh giá nhất
              </h3>
              <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                Xếp hạng theo số lượt đánh giá thực tế trong SQL Server
              </p>
            </div>
            <MapPin size={16} strokeWidth={1.5} style={{ color: "var(--tw-ink-muted)" }} />
          </div>
          {loading ? (
            <SkeletonBlock className="h-44 w-full" />
          ) : (
            <HorizontalBarChart data={topDestinations} unit="đánh giá" />
          )}
        </div>

        <div
          className="lg:col-span-6 rounded-lg p-5 min-w-0"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3
                className="tw-font-display text-lg"
                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
              >
                Phân bổ theo danh mục
              </h3>
              <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                Cơ cấu điểm đến qua các nhóm trải nghiệm du lịch
              </p>
            </div>
            <Link
              href="/admin/categories"
              className="text-xs"
              style={{ fontWeight: 500, color: "var(--tw-accent)" }}
            >
              Xem danh mục
            </Link>
          </div>
          {loading ? (
            <SkeletonBlock className="h-44 w-full" />
          ) : (
            <HorizontalBarChart data={categoryDistribution} unit="địa điểm" />
          )}
        </div>
      </section>

      {/* Third Row: User Growth + Recent Trips & Conversations */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div
          className="lg:col-span-5 rounded-lg p-5 min-w-0"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <h3
            className="tw-font-display text-lg mb-1"
            style={{ fontWeight: 500, color: "var(--tw-ink)" }}
          >
            Tăng trưởng tài khoản
          </h3>
          <p className="text-xs mb-4" style={{ color: "var(--tw-ink-muted)" }}>
            Tổng hợp từ mốc thời gian tạo tài khoản thực tế
          </p>
          {users !== null ? (
            <TimelineAreaChart points={userGrowthPoints} />
          ) : (
            <DataSlotNotice
              title="Chưa thể hiển thị biểu đồ tăng trưởng"
              detail="Endpoint /api/v1/users/ yêu cầu phiên đăng nhập hợp lệ. Vui lòng đăng nhập ở thanh trên để nạp dữ liệu người dùng thực tế."
            />
          )}
        </div>

        <div
          className="lg:col-span-7 rounded-lg p-5 min-w-0"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3
                className="tw-font-display text-lg"
                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
              >
                Hoạt động hành trình &amp; Hội thoại AI gần đây
              </h3>
              <p className="text-xs mt-0.5" style={{ color: "var(--tw-ink-muted)" }}>
                Các chuyến đi và phiên tư vấn mới cập nhật
              </p>
            </div>
            <div className="flex items-center gap-3">
              <Link
                href="/admin/trips"
                className="text-xs inline-flex items-center gap-1"
                style={{ fontWeight: 500, color: "var(--tw-accent)" }}
              >
                <RouteIcon size={14} strokeWidth={1.5} />
                <span>Chuyến đi</span>
              </Link>
              <Link
                href="/admin/ai"
                className="text-xs inline-flex items-center gap-1"
                style={{ fontWeight: 500, color: "var(--tw-accent)" }}
              >
                <Cpu size={14} strokeWidth={1.5} />
                <span>AI Center</span>
              </Link>
            </div>
          </div>

          {trips === null && conversations === null ? (
            <DataSlotNotice
              title="Yêu cầu xác thực để đọc nhật ký chuyến đi & hội thoại"
              detail="Đăng nhập tài khoản TravelWise để đồng bộ danh sách chuyến đi (/api/v1/trips) và hội thoại AI (/api/v1/conversations/)."
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div>
                <p
                  className="text-xs mb-2.5"
                  style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
                >
                  Lịch trình mới nhất
                </p>
                {trips && trips.length > 0 ? (
                  <ul className="divide-y" style={{ borderColor: "var(--tw-border)" }}>
                    {trips.slice(0, 4).map((t) => (
                      <li key={t.id} className="py-2.5 flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p
                            className="text-xs truncate"
                            style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                          >
                            {t.name || `Chuyến đi ${t.destination_city || ""}`}
                          </p>
                          <p className="text-[11px] tw-tabular" style={{ color: "var(--tw-ink-muted)" }}>
                            {t.destination_city || "Việt Nam"} · {t.days_count} ngày
                          </p>
                        </div>
                        <StatusBadge
                          label={t.status}
                          tone={
                            t.status === "CONFIRMED"
                              ? "success"
                              : t.status === "GENERATED"
                              ? "accent"
                              : "neutral"
                          }
                        />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs py-4" style={{ color: "var(--tw-ink-muted)" }}>
                    Chưa có chuyến đi nào được lưu
                  </p>
                )}
              </div>

              <div>
                <p
                  className="text-xs mb-2.5"
                  style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
                >
                  Hội thoại AI gần nhất
                </p>
                {conversations && conversations.length > 0 ? (
                  <ul className="divide-y" style={{ borderColor: "var(--tw-border)" }}>
                    {conversations.slice(0, 4).map((c) => (
                      <li key={c.id} className="py-2.5 flex items-center justify-between gap-2">
                        <p
                          className="text-xs truncate min-w-0"
                          style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                        >
                          {c.title || `Hội thoại #${c.id}`}
                        </p>
                        <span
                          className="tw-tabular tw-font-mono text-[11px] shrink-0"
                          style={{ color: "var(--tw-ink-muted)" }}
                        >
                          {formatAdminDate(c.updated_at)}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs py-4" style={{ color: "var(--tw-ink-muted)" }}>
                    Chưa có hội thoại nào
                  </p>
                )}
              </div>
            </div>
          )}

          <div className="mt-5 pt-4" style={{ borderTop: "1px solid var(--tw-border)" }}>
            <DataSlotNotice
              title="Thống kê lịch sử Voice Sessions LiveKit"
              detail="Backend hiện cung cấp trạng thái cấu hình và cấp token phòng (/api/v1/livekit/status, /token), chưa lưu bảng tổng hợp lịch sử phiên thoại toàn hệ thống."
            />
          </div>
        </div>
      </section>
    </div>
  );
}
