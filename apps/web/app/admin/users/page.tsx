"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Search, Shield, Trash2, Users } from "lucide-react";
import {
  AdminPageHeader,
  DataSlotNotice,
  EmptyState,
  ErrorBanner,
  SkeletonBlock,
  SlideOverDrawer,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";
import { SegmentedBar } from "@/components/admin/AdminCharts";
import { adminService, formatAdminDateTime } from "@/services/admin.service";
import { useAuth } from "@/hooks/useAuth";
import type { AdminUser } from "@/types/admin";

export default function AdminUsersPage() {
  const { user: currentUser, isAuthenticated } = useAuth();

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<"ALL" | "ADMIN" | "USER">("ALL");
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "INACTIVE">("ALL");

  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);
  const [editFullName, setEditFullName] = useState("");
  const [editAvatarUrl, setEditAvatarUrl] = useState("");
  const [editIsActive, setEditIsActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await adminService.listUsers();
      setUsers(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể tải danh sách người dùng (yêu cầu đăng nhập)"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      if (isAuthenticated) {
        void loadUsers();
      } else {
        setLoading(false);
      }
    });
    return () => {
      active = false;
    };
  }, [isAuthenticated, loadUsers]);

  const filteredUsers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return users.filter((u) => {
      if (roleFilter !== "ALL" && u.role.toUpperCase() !== roleFilter) return false;
      if (statusFilter === "ACTIVE" && !u.is_active) return false;
      if (statusFilter === "INACTIVE" && u.is_active) return false;
      if (!q) return true;
      return (
        u.email.toLowerCase().includes(q) ||
        (u.full_name ?? "").toLowerCase().includes(q)
      );
    });
  }, [users, searchQuery, roleFilter, statusFilter]);

  const openUserDetail = (u: AdminUser) => {
    setSelectedUser(u);
    setEditFullName(u.full_name ?? "");
    setEditAvatarUrl(u.avatar_url ?? "");
    setEditIsActive(u.is_active);
    setActionMsg(null);
  };

  const handleSaveUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUser) return;
    setSaving(true);
    setActionMsg(null);
    try {
      const updated = await adminService.updateUser(selectedUser.id, {
        full_name: editFullName.trim() || null,
        avatar_url: editAvatarUrl.trim() || null,
        is_active: editIsActive,
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      setSelectedUser(updated);
      setActionMsg("Đã cập nhật hồ sơ người dùng");
    } catch (err) {
      setActionMsg(
        err instanceof Error ? err.message : "Không thể cập nhật người dùng"
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteUser = async (u: AdminUser) => {
    if (!window.confirm(`Xác nhận xóa tài khoản ${u.email}?`)) return;
    setSaving(true);
    setActionMsg(null);
    try {
      await adminService.deleteUser(u.id);
      setUsers((prev) => prev.filter((item) => item.id !== u.id));
      setSelectedUser(null);
    } catch (err) {
      setActionMsg(err instanceof Error ? err.message : "Không thể xóa tài khoản");
    } finally {
      setSaving(false);
    }
  };

  const adminCount = users.filter((u) => u.role.toUpperCase() === "ADMIN").length;
  const activeCount = users.filter((u) => u.is_active).length;

  return (
    <div className="space-y-6">
      <AdminPageHeader
        title="Quản lý Người dùng"
        subtitle="Danh bạ tài khoản, phân quyền vai trò và kiểm soát trạng thái hoạt động"
      />

      {!isAuthenticated ? (
        <DataSlotNotice
          title="Yêu cầu đăng nhập để truy cập danh bạ người dùng"
          detail="Endpoint GET /api/v1/users/ được bảo vệ bằng JWT. Nhấn Đăng nhập ở góc trên bên phải để tải danh sách tài khoản thực tế."
        />
      ) : (
        <>
          {error && <ErrorBanner message={error} onRetry={loadUsers} />}

          {/* Distribution overview */}
          {users.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div
                className="p-5 rounded-lg"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                }}
              >
                <p
                  className="text-xs mb-3"
                  style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                >
                  Phân bổ trạng thái tài khoản
                </p>
                <SegmentedBar
                  segments={[
                    { label: "Đang hoạt động", value: activeCount, tone: "success" },
                    {
                      label: "Tạm khóa",
                      value: users.length - activeCount,
                      tone: "warning",
                    },
                  ]}
                />
              </div>
              <div
                className="p-5 rounded-lg"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                }}
              >
                <p
                  className="text-xs mb-3"
                  style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                >
                  Phân quyền vai trò
                </p>
                <SegmentedBar
                  segments={[
                    { label: "ADMIN", value: adminCount, tone: "gold" },
                    {
                      label: "USER",
                      value: users.length - adminCount,
                      tone: "accent",
                    },
                  ]}
                />
              </div>
            </div>
          )}

          {/* Filters */}
          <div className="flex flex-wrap items-center justify-between gap-3">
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
                  placeholder="Tìm theo tên hoặc email"
                  aria-label="Tìm kiếm người dùng"
                  className="h-9 w-full pl-9 pr-3 rounded-md text-xs"
                  style={{
                    backgroundColor: "var(--tw-surface)",
                    border: "1px solid var(--tw-border-strong)",
                    color: "var(--tw-ink)",
                  }}
                />
              </div>

              <select
                value={roleFilter}
                onChange={(e) =>
                  setRoleFilter(e.target.value as "ALL" | "ADMIN" | "USER")
                }
                aria-label="Lọc theo vai trò"
                className="h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              >
                <option value="ALL">Tất cả vai trò</option>
                <option value="ADMIN">ADMIN</option>
                <option value="USER">USER</option>
              </select>

              <select
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as "ALL" | "ACTIVE" | "INACTIVE")
                }
                aria-label="Lọc theo trạng thái"
                className="h-9 px-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border-strong)",
                  color: "var(--tw-ink)",
                }}
              >
                <option value="ALL">Mọi trạng thái</option>
                <option value="ACTIVE">Đang hoạt động</option>
                <option value="INACTIVE">Tạm khóa</option>
              </select>
            </div>

            <span className="tw-tabular tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
              {filteredUsers.length} tài khoản
            </span>
          </div>

          {/* Directory Table */}
          {loading ? (
            <SkeletonBlock className="h-64 w-full" />
          ) : filteredUsers.length === 0 ? (
            <EmptyState
              icon={<Users size={20} strokeWidth={1.5} />}
              title="Không tìm thấy tài khoản phù hợp"
              description="Điều chỉnh từ khóa tìm kiếm hoặc bộ lọc vai trò, trạng thái."
            />
          ) : (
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
                      <th>Người dùng</th>
                      <th>Vai trò</th>
                      <th>Trạng thái</th>
                      <th className="hidden md:table-cell">Ngày tạo</th>
                      <th className="hidden lg:table-cell">Cập nhật gần nhất</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredUsers.map((u) => (
                      <tr
                        key={u.id}
                        onClick={() => openUserDetail(u)}
                        className="cursor-pointer"
                      >
                        <td>
                          <div className="flex items-center gap-3 min-w-[200px]">
                            <span
                              className="w-8 h-8 rounded-md flex items-center justify-center text-xs shrink-0"
                              style={{
                                backgroundColor: "var(--tw-surface-sand)",
                                color: "var(--tw-ink)",
                                fontWeight: 500,
                              }}
                            >
                              {(u.full_name || u.email)[0].toUpperCase()}
                            </span>
                            <div className="min-w-0">
                              <p
                                className="truncate max-w-[220px]"
                                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                              >
                                {u.full_name || "Chưa đặt tên"}
                                {currentUser?.id === u.id ? " (Bạn)" : ""}
                              </p>
                              <p
                                className="text-xs truncate max-w-[240px]"
                                style={{ color: "var(--tw-ink-muted)" }}
                              >
                                {u.email}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td>
                          <StatusBadge
                            label={u.role}
                            tone={u.role.toUpperCase() === "ADMIN" ? "gold" : "accent"}
                          />
                        </td>
                        <td>
                          <StatusBadge
                            label={u.is_active ? "Đang hoạt động" : "Tạm khóa"}
                            tone={u.is_active ? "success" : "danger"}
                          />
                        </td>
                        <td className="hidden md:table-cell">
                          <span
                            className="tw-tabular tw-font-mono text-xs"
                            style={{ color: "var(--tw-ink-muted)" }}
                          >
                            {formatAdminDateTime(u.created_at)}
                          </span>
                        </td>
                        <td className="hidden lg:table-cell">
                          <span
                            className="tw-tabular tw-font-mono text-xs"
                            style={{ color: "var(--tw-ink-muted)" }}
                          >
                            {formatAdminDateTime(u.updated_at)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}

      {/* User Detail & Edit Drawer */}
      <SlideOverDrawer
        open={selectedUser !== null}
        title={selectedUser?.full_name || selectedUser?.email || "Chi tiết tài khoản"}
        subtitle={selectedUser ? `ID ${selectedUser.id} · ${selectedUser.email}` : undefined}
        onClose={() => setSelectedUser(null)}
      >
        {selectedUser && (
          <div className="space-y-6">
            <div
              className="p-4 rounded-md flex items-center justify-between"
              style={{ backgroundColor: "var(--tw-surface-muted)" }}
            >
              <div className="flex items-center gap-2.5 text-xs">
                <Shield size={16} strokeWidth={1.5} style={{ color: "var(--tw-gold)" }} />
                <div>
                  <p style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                    Vai trò: {selectedUser.role}
                  </p>
                  <p style={{ color: "var(--tw-ink-muted)" }}>
                    Tạo lúc {formatAdminDateTime(selectedUser.created_at)}
                  </p>
                </div>
              </div>
              <StatusBadge
                label={selectedUser.is_active ? "Hoạt động" : "Tạm khóa"}
                tone={selectedUser.is_active ? "success" : "danger"}
              />
            </div>

            <form onSubmit={handleSaveUser} className="space-y-4">
              <div>
                <label
                  htmlFor="user-fullname"
                  className="block text-xs mb-1.5"
                  style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
                >
                  Họ và tên
                </label>
                <input
                  id="user-fullname"
                  type="text"
                  value={editFullName}
                  onChange={(e) => setEditFullName(e.target.value)}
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
                  htmlFor="user-avatar"
                  className="block text-xs mb-1.5"
                  style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
                >
                  URL ảnh đại diện
                </label>
                <input
                  id="user-avatar"
                  type="url"
                  value={editAvatarUrl}
                  onChange={(e) => setEditAvatarUrl(e.target.value)}
                  placeholder="https://..."
                  className="w-full h-9 px-3 rounded-md text-xs"
                  style={{
                    backgroundColor: "var(--tw-bg)",
                    border: "1px solid var(--tw-border-strong)",
                    color: "var(--tw-ink)",
                  }}
                />
              </div>

              <label className="flex items-center gap-2.5 text-xs cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={editIsActive}
                  onChange={(e) => setEditIsActive(e.target.checked)}
                />
                <span style={{ color: "var(--tw-ink)" }}>
                  Tài khoản đang được kích hoạt (is_active)
                </span>
              </label>

              {actionMsg && (
                <p className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                  {actionMsg}
                </p>
              )}

              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleDeleteUser(selectedUser)}
                  className="h-9 px-3 rounded-md inline-flex items-center gap-1.5 text-xs cursor-pointer disabled:opacity-55"
                  style={{
                    backgroundColor: "var(--tw-danger-tint)",
                    color: "var(--tw-danger)",
                    fontWeight: 500,
                  }}
                >
                  <Trash2 size={14} strokeWidth={1.5} />
                  <span>Xóa tài khoản</span>
                </button>

                <button
                  type="submit"
                  disabled={saving}
                  className="h-9 px-4 rounded-md text-xs cursor-pointer disabled:opacity-55"
                  style={{
                    backgroundColor: "var(--tw-accent)",
                    color: "var(--tw-accent-ink)",
                    fontWeight: 500,
                  }}
                >
                  {saving ? "Đang lưu..." : "Lưu thay đổi"}
                </button>
              </div>
            </form>

            <DataSlotNotice
              title="Đổi vai trò (Role Promotion)"
              detail="Schema UpdateUserRequest hiện hỗ trợ full_name, avatar_url và is_active qua PATCH /api/v1/users/{id}; chưa có endpoint cấp quyền ADMIN trực tiếp qua API."
            />
          </div>
        )}
      </SlideOverDrawer>
    </div>
  );
}
