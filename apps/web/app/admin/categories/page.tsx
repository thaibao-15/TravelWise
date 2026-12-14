"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, FolderKanban, Plus } from "lucide-react";
import {
  AdminModal,
  AdminPageHeader,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
} from "@/components/admin/AdminPrimitives";
import { HorizontalBarChart } from "@/components/admin/AdminCharts";
import { adminService } from "@/services/admin.service";
import type { AdminCategory, AdminPlace } from "@/types/admin";

export default function AdminCategoriesPage() {
  const [categories, setCategories] = useState<AdminCategory[]>([]);
  const [places, setPlaces] = useState<AdminPlace[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [addOpen, setAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cats, pl] = await Promise.all([
        adminService.listCategories(),
        adminService.listPlaces(null, 0, 200),
      ]);
      setCategories(cats);
      setPlaces(pl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadData();
    });
    return () => {
      active = false;
    };
  }, [loadData]);

  const placeCountByCategory = useMemo(() => {
    const map = new Map<number, number>();
    for (const p of places) {
      if (p.is_deleted || !p.category_id) continue;
      map.set(p.category_id, (map.get(p.category_id) ?? 0) + 1);
    }
    return map;
  }, [places]);

  const chartData = useMemo(() => {
    return categories
      .map((c) => ({
        label: c.name,
        value: placeCountByCategory.get(c.id) ?? 0,
      }))
      .sort((a, b) => b.value - a.value);
  }, [categories, placeCountByCategory]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await adminService.createCategory({
        name: name.trim(),
        description: description.trim() || null,
      });
      setAddOpen(false);
      setName("");
      setDescription("");
      await loadData();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : "Không thể tạo danh mục (cần đăng nhập)"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Phân loại Điểm đến"
        subtitle="Hệ thống danh mục du lịch dùng cho lọc tìm kiếm, lập lịch trình và xếp hạng địa điểm"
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
            <span>Thêm danh mục</span>
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {loading ? (
        <SkeletonBlock className="h-64 w-full" />
      ) : categories.length === 0 ? (
        <EmptyState
          icon={<FolderKanban size={20} strokeWidth={1.5} />}
          title="Chưa có danh mục nào"
          description="Tạo danh mục đầu tiên để phân nhóm địa điểm du lịch."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div
            className="lg:col-span-7 rounded-lg overflow-hidden"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <div className="overflow-x-auto">
              <table className="tw-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Tên danh mục</th>
                    <th className="hidden sm:table-cell">Mô tả</th>
                    <th>Địa điểm</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {categories.map((cat) => {
                    const count = placeCountByCategory.get(cat.id) ?? 0;
                    return (
                      <tr key={cat.id}>
                        <td className="tw-tabular tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                          {cat.id}
                        </td>
                        <td style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                          {cat.name}
                        </td>
                        <td className="hidden sm:table-cell text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                          {cat.description || "Không có mô tả"}
                        </td>
                        <td className="tw-tabular tw-font-mono text-xs" style={{ color: "var(--tw-ink)" }}>
                          {count}
                        </td>
                        <td className="text-right">
                          <Link
                            href={`/admin/destinations?category=${cat.id}`}
                            className="inline-flex items-center gap-1 text-xs"
                            style={{ fontWeight: 500, color: "var(--tw-accent)" }}
                          >
                            <span>Xem</span>
                            <ArrowRight size={13} strokeWidth={1.5} />
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div
            className="lg:col-span-5 rounded-lg p-5"
            style={{
              backgroundColor: "var(--tw-surface)",
              border: "1px solid var(--tw-border)",
            }}
          >
            <h2
              className="tw-font-display text-lg mb-1"
              style={{ fontWeight: 500, color: "var(--tw-ink)" }}
            >
              Mật độ phân bổ địa điểm
            </h2>
            <p className="text-xs mb-4" style={{ color: "var(--tw-ink-muted)" }}>
              Số lượng điểm đến thực tế thuộc từng danh mục
            </p>
            <HorizontalBarChart data={chartData} unit="địa điểm" />
          </div>
        </div>
      )}

      <AdminModal
        open={addOpen}
        title="Tạo danh mục mới"
        onClose={() => setAddOpen(false)}
      >
        <form onSubmit={handleCreate} className="space-y-4">
          {submitError && (
            <div
              className="px-3 py-2 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-danger-tint)",
                color: "var(--tw-danger)",
              }}
            >
              {submitError}
            </div>
          )}
          <div>
            <label
              htmlFor="cat-name"
              className="block text-xs mb-1.5"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Tên danh mục
            </label>
            <input
              id="cat-name"
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ví dụ: Làng nghề truyền thống"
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
              htmlFor="cat-desc"
              className="block text-xs mb-1.5"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Mô tả
            </label>
            <textarea
              id="cat-desc"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Mô tả ngắn cho danh mục..."
              className="w-full p-3 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>
          <div className="flex justify-end gap-2">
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
              disabled={submitting}
              className="h-9 px-4 rounded-md text-xs cursor-pointer disabled:opacity-55"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              {submitting ? "Đang lưu..." : "Tạo danh mục"}
            </button>
          </div>
        </form>
      </AdminModal>
    </div>
  );
}
