"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Download,
  FileJson,
  FileSpreadsheet,
  HardDrive,
  Image as ImageIcon,
  RefreshCw,
  Search,
} from "lucide-react";
import { adminService, resolveAdminImageUrl } from "@/services/admin.service";
import type {
  AdminCategory,
  AdminConversation,
  AdminPlace,
  AdminTripSummary,
  AdminUser,
  MediaSuggestionItem,
} from "@/types/admin";
import {
  AdminPageHeader,
  ErrorBanner,
  SkeletonBlock,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

function downloadTextFile(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function escapeCsvCell(value: unknown): string {
  const str = value === null || value === undefined ? "" : String(value);
  return `"${str.replace(/"/g, '""')}"`;
}

export default function AdminDataManagementPage() {
  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [trips, setTrips] = useState<AdminTripSummary[] | null>(null);
  const [conversations, setConversations] = useState<AdminConversation[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Media Suggester Explorer
  const [mediaQuery, setMediaQuery] = useState("Hội An");
  const [mediaItems, setMediaItems] = useState<MediaSuggestionItem[]>([]);
  const [mediaLoading, setMediaLoading] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);

  const loadDatasets = useCallback(async () => {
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
      setError("Không thể kết nối các API dữ liệu từ backend FastAPI.");
    }
    setLoading(false);
  }, []);

  const searchMediaAssets = useCallback(async (queryText: string) => {
    const trimmed = queryText.trim();
    if (!trimmed) return;
    setMediaLoading(true);
    setMediaError(null);
    try {
      const items = await adminService.suggestMedia(trimmed);
      setMediaItems(items);
    } catch (err) {
      setMediaError(err instanceof Error ? err.message : "Không thể tìm kiếm media địa điểm");
    } finally {
      setMediaLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      void loadDatasets();
      void searchMediaAssets("Hội An");
    });
    return () => {
      active = false;
    };
  }, [loadDatasets, searchMediaAssets]);

  const exportPlacesCSV = () => {
    const headers = ["id", "name", "category_id", "address", "rating_avg", "review_count", "is_deleted", "latitude", "longitude"];
    const rows = places.map((p) =>
      [p.id, p.name, p.category_id, p.address, p.rating_avg, p.review_count, p.is_deleted, p.latitude, p.longitude]
        .map(escapeCsvCell)
        .join(",")
    );
    downloadTextFile(
      "travelwise-destinations.csv",
      [headers.join(","), ...rows].join("\n"),
      "text/csv;charset=utf-8"
    );
  };

  const datasets = [
    {
      name: "Điểm đến (Places)",
      endpoint: "GET /api/v1/places/",
      count: places.length,
      available: true,
      onJson: () =>
        downloadTextFile(
          "travelwise-places.json",
          JSON.stringify(places, null, 2),
          "application/json"
        ),
      onCsv: exportPlacesCSV,
    },
    {
      name: "Danh mục (Categories)",
      endpoint: "GET /api/v1/categories/",
      count: categories.length,
      available: true,
      onJson: () =>
        downloadTextFile(
          "travelwise-categories.json",
          JSON.stringify(categories, null, 2),
          "application/json"
        ),
    },
    {
      name: "Người dùng (Users)",
      endpoint: "GET /api/v1/users/",
      count: users?.length ?? null,
      available: users !== null,
      onJson: () =>
        users &&
        downloadTextFile(
          "travelwise-users.json",
          JSON.stringify(users, null, 2),
          "application/json"
        ),
    },
    {
      name: "Chuyến đi (Trips)",
      endpoint: "GET /api/v1/trips",
      count: trips?.length ?? null,
      available: trips !== null,
      onJson: () =>
        trips &&
        downloadTextFile(
          "travelwise-trips.json",
          JSON.stringify(trips, null, 2),
          "application/json"
        ),
    },
    {
      name: "Hội thoại AI (Conversations)",
      endpoint: "GET /api/v1/conversations/",
      count: conversations?.length ?? null,
      available: conversations !== null,
      onJson: () =>
        conversations &&
        downloadTextFile(
          "travelwise-conversations.json",
          JSON.stringify(conversations, null, 2),
          "application/json"
        ),
    },
  ];

  return (
    <div>
      <AdminPageHeader
        title="Quản lý Dữ liệu & Media"
        subtitle="Kiểm kê khối lượng bản ghi SQL Server thực tế, xuất dữ liệu JSON/CSV và tra cứu tài nguyên ảnh địa điểm qua media proxy."
        actions={
          <button
            type="button"
            onClick={() => void loadDatasets()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs cursor-pointer"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border-strong)",
              color: "var(--tw-ink)",
              fontWeight: 500,
            }}
          >
            <RefreshCw size={14} strokeWidth={1.5} />
            Đồng bộ lại
          </button>
        }
      />

      {error && (
        <div className="mb-6">
          <ErrorBanner message={error} onRetry={() => void loadDatasets()} />
        </div>
      )}

      {/* Dataset Inventory Ledger */}
      <section
        className="rounded-lg overflow-hidden mb-7"
        style={{
          backgroundColor: "var(--tw-surface)",
          border: "1px solid var(--tw-border)",
        }}
      >
        <div className="px-5 py-4 flex items-center justify-between gap-3" style={{ borderBottom: "1px solid var(--tw-border)" }}>
          <div className="flex items-center gap-2">
            <HardDrive size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
            <h2 className="text-base" style={{ fontWeight: 500 }}>
              Kiểm kê tập dữ liệu & Xuất bản ghi
            </h2>
          </div>
          <span className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
            Dữ liệu tải trực tiếp từ FastAPI
          </span>
        </div>

        {loading ? (
          <div className="p-5 space-y-3">
            <SkeletonBlock className="h-11 w-full" />
            <SkeletonBlock className="h-11 w-full" />
            <SkeletonBlock className="h-11 w-full" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="tw-table">
              <thead>
                <tr>
                  <th>Tập dữ liệu</th>
                  <th>Endpoint nguồn</th>
                  <th>Trạng thái</th>
                  <th className="text-right">Số bản ghi</th>
                  <th className="text-right">Xuất dữ liệu</th>
                </tr>
              </thead>
              <tbody>
                {datasets.map((ds) => (
                  <tr key={ds.name}>
                    <td style={{ fontWeight: 500 }}>{ds.name}</td>
                    <td className="tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                      {ds.endpoint}
                    </td>
                    <td>
                      <StatusBadge
                        label={ds.available ? "Đã đồng bộ" : "Yêu cầu đăng nhập"}
                        tone={ds.available ? "success" : "warning"}
                      />
                    </td>
                    <td className="text-right tw-font-mono tw-tabular text-sm">
                      {ds.count !== null ? ds.count.toLocaleString("vi-VN") : "—"}
                    </td>
                    <td className="text-right">
                      <div className="inline-flex items-center gap-2">
                        {ds.onCsv && (
                          <button
                            type="button"
                            disabled={!ds.available}
                            onClick={ds.onCsv}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs cursor-pointer disabled:opacity-40"
                            style={{
                              backgroundColor: "var(--tw-surface-muted)",
                              color: "var(--tw-ink)",
                            }}
                          >
                            <FileSpreadsheet size={13} strokeWidth={1.5} />
                            CSV
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={!ds.available}
                          onClick={ds.onJson}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs cursor-pointer disabled:opacity-40"
                          style={{
                            backgroundColor: "var(--tw-accent-tint)",
                            color: "var(--tw-accent)",
                            fontWeight: 500,
                          }}
                        >
                          <FileJson size={13} strokeWidth={1.5} />
                          JSON
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Media Suggestion & Image Proxy Verification */}
      <section
        className="rounded-lg p-5"
        style={{
          backgroundColor: "var(--tw-surface)",
          border: "1px solid var(--tw-border)",
        }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 mb-5" style={{ borderBottom: "1px solid var(--tw-border)" }}>
          <div className="flex items-center gap-2">
            <ImageIcon size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
            <div>
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Trình tra cứu Media & Image Proxy
              </h2>
              <p className="text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                Gợi ý ảnh địa danh qua `GET /api/v1/media/suggest` và tải an toàn qua `image-proxy`.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <Search
                size={14}
                strokeWidth={1.5}
                className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                style={{ color: "var(--tw-ink-muted)" }}
              />
              <input
                type="search"
                value={mediaQuery}
                onChange={(e) => setMediaQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void searchMediaAssets(mediaQuery);
                }}
                aria-label="Từ khóa tìm ảnh địa điểm"
                className="h-9 w-56 pl-8 pr-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface-muted)",
                  border: "1px solid var(--tw-border)",
                  color: "var(--tw-ink)",
                }}
              />
            </div>
            <button
              type="button"
              onClick={() => void searchMediaAssets(mediaQuery)}
              disabled={mediaLoading}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-md text-xs cursor-pointer disabled:opacity-50"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              <Download size={13} strokeWidth={1.6} />
              {mediaLoading ? "Đang tìm..." : "Tra cứu"}
            </button>
          </div>
        </div>

        {mediaError && (
          <div className="mb-4">
            <ErrorBanner message={mediaError} />
          </div>
        )}

        {mediaLoading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <SkeletonBlock className="h-44" />
            <SkeletonBlock className="h-44" />
            <SkeletonBlock className="h-44" />
            <SkeletonBlock className="h-44" />
          </div>
        ) : mediaItems.length === 0 ? (
          <p className="py-10 text-center text-xs" style={{ color: "var(--tw-ink-muted)" }}>
            Không tìm thấy media cho từ khóa &ldquo;{mediaQuery}&rdquo;.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {mediaItems.map((item, idx) => {
              const imgSrc = resolveAdminImageUrl(item.url) ?? item.url;
              return (
                <figure
                  key={`${item.url}-${idx}`}
                  className="rounded-md overflow-hidden"
                  style={{
                    backgroundColor: "var(--tw-bg)",
                    border: "1px solid var(--tw-border)",
                  }}
                >
                  <div className="aspect-[16/10] w-full overflow-hidden" style={{ backgroundColor: "var(--tw-surface-muted)" }}>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={imgSrc}
                      alt={item.title || item.place_name || "Travel destination"}
                      className="w-full h-full object-cover"
                    />
                  </div>
                  <figcaption className="p-3">
                    <p className="text-xs truncate" style={{ fontWeight: 500 }}>
                      {item.title || item.place_name || "Hình ảnh địa điểm"}
                    </p>
                    <p className="mt-1 text-[11px] truncate" style={{ color: "var(--tw-ink-muted)" }}>
                      {item.description || item.type}
                    </p>
                  </figcaption>
                </figure>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
