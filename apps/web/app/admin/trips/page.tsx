"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Calendar, Clock, MapPin, Route as RouteIcon, Trash2 } from "lucide-react";
import {
  AdminPageHeader,
  DataSlotNotice,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";
import { AdminMapCanvas } from "@/components/admin/AdminMapCanvas";
import {
  adminService,
  formatAdminDate,
  formatVnd,
  resolveAdminImageUrl,
} from "@/services/admin.service";
import { useAuth } from "@/hooks/useAuth";
import type { AdminItineraryDetail, AdminTripSummary } from "@/types/admin";
import type { MapPlace } from "@/components/map/TravelMap";

export default function AdminTripsPage() {
  const { isAuthenticated } = useAuth();

  const [trips, setTrips] = useState<AdminTripSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedTripId, setSelectedTripId] = useState<number | null>(null);
  const [itinerary, setItinerary] = useState<AdminItineraryDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [activeDay, setActiveDay] = useState<number>(1);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadItinerary = useCallback(async (tripId: number) => {
    setSelectedTripId(tripId);
    setDetailLoading(true);
    setActionMsg(null);
    try {
      const detail = await adminService.getTripItinerary(tripId);
      setItinerary(detail);
      setActiveDay(detail.days?.[0]?.day_number ?? 1);
    } catch {
      setItinerary(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const loadTrips = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminService.listTrips(0, 50, statusFilter);
      setTrips(res.items);
      setTotal(res.total);
      if (res.items.length > 0) {
        setSelectedTripId((prev) => {
          if (prev === null) {
            void loadItinerary(res.items[0].id);
            return res.items[0].id;
          }
          return prev;
        });
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể tải danh sách chuyến đi (yêu cầu đăng nhập)"
      );
    } finally {
      setLoading(false);
    }
  }, [statusFilter, loadItinerary]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      if (isAuthenticated) {
        void loadTrips();
      } else {
        setLoading(false);
      }
    });
    return () => {
      active = false;
    };
  }, [isAuthenticated, loadTrips]);

  const currentDay = useMemo(() => {
    if (!itinerary || !itinerary.days.length) return null;
    return (
      itinerary.days.find((d) => d.day_number === activeDay) ?? itinerary.days[0]
    );
  }, [itinerary, activeDay]);

  const mapPlaces = useMemo<MapPlace[]>(() => {
    if (!currentDay) return [];
    return currentDay.activities
      .filter(
        (act) =>
          act.place &&
          act.place.latitude != null &&
          act.place.longitude != null
      )
      .map((act, idx) => ({
        id: act.place!.place_id,
        name: act.place!.name,
        description: act.description || act.place!.description,
        address: act.place!.address,
        latitude: act.place!.latitude,
        longitude: act.place!.longitude,
        order: idx + 1,
        day_number: currentDay.day_number,
        time:
          act.start_time && act.end_time
            ? `${act.start_time} - ${act.end_time}`
            : act.start_time,
        badge_label: String(idx + 1),
        image_url: resolveAdminImageUrl(act.place!.image_url) ?? undefined,
      }));
  }, [currentDay]);

  const handleStatusChange = async (newStatus: string) => {
    if (!selectedTripId) return;
    setActionMsg(null);
    try {
      const updated = await adminService.updateTrip(selectedTripId, {
        status: newStatus,
      });
      setTrips((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      if (itinerary) {
        setItinerary({ ...itinerary, status: updated.status });
      }
      setActionMsg(`Đã cập nhật trạng thái sang ${updated.status}`);
    } catch (err) {
      setActionMsg(
        err instanceof Error ? err.message : "Không thể cập nhật trạng thái"
      );
    }
  };

  const handleDeleteTrip = async (tripId: number) => {
    if (!window.confirm("Xác nhận xóa chuyến đi và toàn bộ lịch trình chi tiết?")) {
      return;
    }
    try {
      await adminService.deleteTrip(tripId);
      const nextTrips = trips.filter((t) => t.id !== tripId);
      setTrips(nextTrips);
      if (selectedTripId === tripId) {
        setSelectedTripId(null);
        setItinerary(null);
        if (nextTrips.length > 0) {
          loadItinerary(nextTrips[0].id);
        }
      }
    } catch (err) {
      setActionMsg(err instanceof Error ? err.message : "Không thể xóa chuyến đi");
    }
  };

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Quản lý Chuyến đi &amp; Lịch trình"
        subtitle="Theo dõi dòng thời gian từng ngày, tuyến điểm trên bản đồ và trạng thái xác nhận lịch trình"
      />

      {!isAuthenticated ? (
        <DataSlotNotice
          title="Yêu cầu đăng nhập để quản lý chuyến đi"
          detail="Endpoint GET /api/v1/trips yêu cầu xác thực JWT. Đăng nhập ở góc trên để xem và quản lý lịch trình các chuyến đi."
        />
      ) : (
        <>
          {error && <ErrorBanner message={error} onRetry={loadTrips} />}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {[
                { key: "ALL", label: "Tất cả" },
                { key: "CONFIRMED", label: "Đã xác nhận" },
                { key: "GENERATED", label: "AI Đã tạo" },
                { key: "DRAFT", label: "Bản nháp" },
              ].map((st) => {
                const active = statusFilter === st.key;
                return (
                  <button
                    key={st.key}
                    type="button"
                    onClick={() => setStatusFilter(st.key)}
                    className="h-8 px-3 rounded-md text-xs cursor-pointer"
                    style={{
                      backgroundColor: active
                        ? "var(--tw-accent)"
                        : "var(--tw-surface)",
                      color: active ? "var(--tw-accent-ink)" : "var(--tw-ink-secondary)",
                      border: "1px solid var(--tw-border)",
                      fontWeight: active ? 500 : 400,
                    }}
                  >
                    {st.label}
                  </button>
                );
              })}
            </div>
            <span className="tw-tabular tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
              {total} chuyến đi
            </span>
          </div>

          {loading ? (
            <SkeletonBlock className="h-96 w-full" />
          ) : trips.length === 0 ? (
            <EmptyState
              icon={<RouteIcon size={20} strokeWidth={1.5} />}
              title="Chưa có chuyến đi nào"
              description="Các chuyến đi do người dùng tạo qua Trợ lý AI hoặc Web Planner sẽ xuất hiện tại đây."
            />
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              {/* Left 4 cols: Trip Selector */}
              <div
                className="lg:col-span-4 rounded-lg overflow-hidden divide-y max-h-[680px] overflow-y-auto"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                  borderColor: "var(--tw-border)",
                }}
              >
                {trips.map((t) => {
                  const isSelected = selectedTripId === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => loadItinerary(t.id)}
                      className="w-full text-left px-4 py-3.5 cursor-pointer transition-colors"
                      style={{
                        backgroundColor: isSelected
                          ? "var(--tw-surface-muted)"
                          : "transparent",
                      }}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p
                          className="text-sm line-clamp-1"
                          style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                        >
                          {t.name || `Chuyến đi ${t.destination_city || ""}`}
                        </p>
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
                      </div>
                      <div
                        className="mt-1.5 flex items-center gap-3 text-xs tw-tabular"
                        style={{ color: "var(--tw-ink-muted)" }}
                      >
                        <span>{t.destination_city || "Việt Nam"}</span>
                        <span>·</span>
                        <span>{t.days_count} ngày</span>
                        {t.start_date && (
                          <>
                            <span>·</span>
                            <span className="tw-font-mono">{formatAdminDate(t.start_date)}</span>
                          </>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Right 8 cols: Timeline + Route Map */}
              <div className="lg:col-span-8 space-y-5 min-w-0">
                {detailLoading ? (
                  <SkeletonBlock className="h-[460px] w-full" />
                ) : !itinerary ? (
                  <EmptyState
                    icon={<Calendar size={20} strokeWidth={1.5} />}
                    title="Chọn một chuyến đi để xem lịch trình"
                    description="Nhấn vào một chuyến đi ở danh sách bên trái để hiển thị timeline từng ngày và bản đồ tuyến đường."
                  />
                ) : (
                  <>
                    {/* Header summary & controls */}
                    <div
                      className="rounded-lg p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                      style={{
                        backgroundColor: "var(--tw-surface)",
                        border: "1px solid var(--tw-border)",
                      }}
                    >
                      <div className="min-w-0">
                        <h2
                          className="tw-font-display text-xl truncate"
                          style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                        >
                          {itinerary.name || `Chuyến đi ${itinerary.destination_city}`}
                        </h2>
                        <p className="text-xs mt-1 tw-tabular" style={{ color: "var(--tw-ink-muted)" }}>
                          {itinerary.destination_city} · {itinerary.duration_days} ngày ·{" "}
                          {itinerary.total_activities} hoạt động · Dự kiến{" "}
                          {formatVnd(itinerary.estimated_total_cost)}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <select
                          value={itinerary.status}
                          onChange={(e) => handleStatusChange(e.target.value)}
                          aria-label="Đổi trạng thái chuyến đi"
                          className="h-8 px-2.5 rounded-md text-xs"
                          style={{
                            backgroundColor: "var(--tw-bg)",
                            border: "1px solid var(--tw-border-strong)",
                            color: "var(--tw-ink)",
                          }}
                        >
                          <option value="DRAFT">DRAFT</option>
                          <option value="GENERATED">GENERATED</option>
                          <option value="CONFIRMED">CONFIRMED</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => handleDeleteTrip(itinerary.trip_id)}
                          aria-label="Xóa chuyến đi"
                          className="h-8 px-2.5 rounded-md inline-flex items-center gap-1.5 text-xs cursor-pointer"
                          style={{
                            backgroundColor: "var(--tw-danger-tint)",
                            color: "var(--tw-danger)",
                          }}
                        >
                          <Trash2 size={14} strokeWidth={1.5} />
                          <span>Xóa</span>
                        </button>
                      </div>
                    </div>

                    {actionMsg && (
                      <p className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                        {actionMsg}
                      </p>
                    )}

                    {/* Day Selector + Timeline + Map */}
                    <div
                      className="rounded-lg overflow-hidden"
                      style={{
                        backgroundColor: "var(--tw-surface)",
                        border: "1px solid var(--tw-border)",
                      }}
                    >
                      {itinerary.days.length > 0 && (
                        <div
                          className="px-4 py-2.5 flex flex-wrap gap-2"
                          style={{ borderBottom: "1px solid var(--tw-border)" }}
                        >
                          {itinerary.days.map((d) => {
                            const active = d.day_number === currentDay?.day_number;
                            return (
                              <button
                                key={d.id}
                                type="button"
                                onClick={() => setActiveDay(d.day_number)}
                                className="h-8 px-3 rounded-md text-xs cursor-pointer tw-tabular"
                                style={{
                                  backgroundColor: active
                                    ? "var(--tw-accent)"
                                    : "var(--tw-surface-muted)",
                                  color: active
                                    ? "var(--tw-accent-ink)"
                                    : "var(--tw-ink-secondary)",
                                  fontWeight: active ? 500 : 400,
                                }}
                              >
                                Ngày {d.day_number}
                                {d.date ? ` (${formatAdminDate(d.date)})` : ""}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      <div className="grid grid-cols-1 xl:grid-cols-12">
                        <div className="xl:col-span-6 p-5">
                          {currentDay && currentDay.activities.length > 0 ? (
                            <ol
                              className="relative pl-5 space-y-5"
                              style={{ borderLeft: "1px solid var(--tw-border-strong)" }}
                            >
                              {currentDay.activities.map((act, idx) => (
                                <li key={act.id} className="relative">
                                  <span
                                    aria-hidden="true"
                                    className="absolute -left-[25px] top-1 w-4 h-4 rounded-full flex items-center justify-center text-[10px] tw-tabular"
                                    style={{
                                      backgroundColor: "var(--tw-accent)",
                                      color: "var(--tw-accent-ink)",
                                      fontWeight: 500,
                                    }}
                                  >
                                    {idx + 1}
                                  </span>
                                  <div className="flex items-center gap-2 text-[11px] tw-tabular tw-font-mono" style={{ color: "var(--tw-ink-muted)" }}>
                                    <Clock size={12} strokeWidth={1.5} />
                                    <span>
                                      {act.start_time || "--:--"} – {act.end_time || "--:--"}
                                    </span>
                                    <span>·</span>
                                    <span>{act.activity_type}</span>
                                  </div>
                                  <p
                                    className="text-sm mt-1"
                                    style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                                  >
                                    {act.place?.name || act.title}
                                  </p>
                                  {act.place?.address && (
                                    <p
                                      className="text-xs mt-0.5 flex items-center gap-1"
                                      style={{ color: "var(--tw-ink-muted)" }}
                                    >
                                      <MapPin size={12} strokeWidth={1.5} />
                                      <span>{act.place.address}</span>
                                    </p>
                                  )}
                                </li>
                              ))}
                            </ol>
                          ) : (
                            <p className="text-xs py-6" style={{ color: "var(--tw-ink-muted)" }}>
                              Ngày này chưa có hoạt động chi tiết được lưu
                            </p>
                          )}
                        </div>

                        <div
                          className="xl:col-span-6 h-[320px] xl:h-auto min-h-[340px]"
                          style={{ borderLeft: "1px solid var(--tw-border)" }}
                        >
                          <AdminMapCanvas
                            places={mapPlaces}
                            height="100%"
                            defaultToUserLocation={false}
                          />
                        </div>
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
