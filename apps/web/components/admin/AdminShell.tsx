"use client";

import React, { useEffect, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AudioLines,
  BarChart3,
  Bell,
  BookOpen,
  Compass,
  Cpu,
  Database,
  ExternalLink,
  FolderKanban,
  LayoutDashboard,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  MessageSquareQuote,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Route as RouteIcon,
  Search,
  Settings,
  Sun,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useAdminTheme } from "@/components/admin/AdminThemeProvider";
import { AdminModal } from "@/components/admin/AdminPrimitives";
import { adminService } from "@/services/admin.service";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ size?: number; strokeWidth?: number }>;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Điều hành",
    items: [
      { label: "Overview", href: "/admin", icon: LayoutDashboard },
      { label: "Analytics", href: "/admin/analytics", icon: BarChart3 },
    ],
  },
  {
    title: "Dữ liệu du lịch",
    items: [
      { label: "Destinations", href: "/admin/destinations", icon: MapPin },
      { label: "Categories", href: "/admin/categories", icon: FolderKanban },
      { label: "Trips", href: "/admin/trips", icon: RouteIcon },
      { label: "Reviews", href: "/admin/reviews", icon: MessageSquareQuote },
    ],
  },
  {
    title: "Nền tảng AI",
    items: [
      { label: "AI Intelligence", href: "/admin/ai", icon: Cpu },
      { label: "Voice AI", href: "/admin/voice", icon: AudioLines },
      { label: "Knowledge Base", href: "/admin/knowledge", icon: BookOpen },
    ],
  },
  {
    title: "Hệ thống",
    items: [
      { label: "Users", href: "/admin/users", icon: Users },
      { label: "Data Management", href: "/admin/data", icon: Database },
      { label: "System Settings", href: "/admin/settings", icon: Settings },
    ],
  },
];

interface ServiceNotice {
  label: string;
  ok: boolean;
  detail: string;
}

const SIDEBAR_STORAGE_KEY = "travelwise_admin_sidebar_collapsed";
const SIDEBAR_EVENT = "tw-admin-sidebar-change";

function subscribeSidebar(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(SIDEBAR_EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(SIDEBAR_EVENT, callback);
  };
}

function getSidebarSnapshot(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function getServerSidebarSnapshot(): boolean {
  return false;
}

function resolveCurrentNavItem(pathname: string) {
  for (const group of NAV_GROUPS) {
    for (const item of group.items) {
      if (item.href === "/admin") {
        if (pathname === "/admin") return { group: group.title, item };
      } else if (pathname.startsWith(item.href)) {
        return { group: group.title, item };
      }
    }
  }
  return { group: "Điều hành", item: NAV_GROUPS[0].items[0] };
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useAdminTheme();
  const { user, isAuthenticated, isLoading: authLoading, login, logout } = useAuth();

  const collapsed = useSyncExternalStore(
    subscribeSidebar,
    getSidebarSnapshot,
    getServerSidebarSnapshot
  );
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginSubmitting, setLoginSubmitting] = useState(false);
  const [notices, setNotices] = useState<ServiceNotice[]>([]);

  const notifRef = useRef<HTMLDivElement | null>(null);
  const profileRef = useRef<HTMLDivElement | null>(null);

  const toggleCollapsed = () => {
    const next = !collapsed;
    try {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, next ? "1" : "0");
    } catch {
      // Ignore
    }
    window.dispatchEvent(new Event(SIDEBAR_EVENT));
  };

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      adminService.getLiveKitStatus(),
      adminService.getTTSStatus(),
      adminService.getSTTStatus(),
    ]).then(([lk, tts, stt]) => {
      if (!active) return;
      const list: ServiceNotice[] = [
        {
          label: "LiveKit WebRTC",
          ok: lk.status === "fulfilled" && lk.value.is_configured,
          detail:
            lk.status === "fulfilled"
              ? lk.value.is_configured
                ? `Agent ${lk.value.agent_name} sẵn sàng`
                : "Chưa cấu hình LiveKit URL/Secret"
              : "Không thể truy vấn /api/v1/livekit/status",
        },
        {
          label: "Blaze TTS",
          ok: tts.status === "fulfilled" && tts.value.is_configured,
          detail:
            tts.status === "fulfilled"
              ? tts.value.is_configured
                ? `Giọng mặc định ${tts.value.speaker_id}`
                : "Thiếu BLAZE_API_KEY"
              : "Không thể truy vấn /api/v1/tts/status",
        },
        {
          label: "Blaze STT",
          ok: stt.status === "fulfilled" && stt.value.is_configured,
          detail:
            stt.status === "fulfilled"
              ? stt.value.is_configured
                ? `Model ${stt.value.model} (${stt.value.language})`
                : "Thiếu cấu hình STT"
              : "Không thể truy vấn /api/v1/stt/status",
        },
      ];
      setNotices(list);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const currentNavItem = resolveCurrentNavItem(pathname);

  const handleQuickSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (!q) return;
    router.push(`/admin/destinations?q=${encodeURIComponent(q)}`);
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    setLoginSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      setLoginModalOpen(false);
      setPassword("");
      router.refresh();
    } catch (err) {
      setLoginError(
        err instanceof Error ? err.message : "Đăng nhập thất bại. Vui lòng thử lại."
      );
    } finally {
      setLoginSubmitting(false);
    }
  };

  const degradedCount = notices.filter((n) => !n.ok).length;

  const renderSidebarLinks = (isCollapsed: boolean) => (
    <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6" aria-label="Điều hướng quản trị">
      {NAV_GROUPS.map((group) => (
        <div key={group.title}>
          {!isCollapsed && (
            <p
              className="px-2.5 mb-2 text-xs"
              style={{ fontWeight: 500, color: "var(--tw-ink-muted)" }}
            >
              {group.title}
            </p>
          )}
          <ul className="space-y-1">
            {group.items.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/admin"
                  ? pathname === "/admin"
                  : pathname.startsWith(item.href);

              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={() => setMobileNavOpen(false)}
                    title={isCollapsed ? item.label : undefined}
                    className={`group relative flex items-center h-9 rounded-md text-[13.5px] transition-colors duration-150 ${
                      isCollapsed ? "justify-center px-2" : "gap-2.5 px-2.5"
                    }`}
                    style={{
                      backgroundColor: isActive
                        ? "var(--tw-accent)"
                        : "transparent",
                      color: isActive
                        ? "var(--tw-accent-ink)"
                        : "var(--tw-ink-secondary)",
                      fontWeight: isActive ? 500 : 400,
                    }}
                  >
                    <span className="w-5 flex items-center justify-center shrink-0">
                      <Icon size={17} strokeWidth={1.5} />
                    </span>
                    {!isCollapsed && <span className="truncate">{item.label}</span>}
                    {isCollapsed && (
                      <span
                        role="tooltip"
                        className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity duration-150 absolute left-full ml-2.5 px-2.5 py-1 rounded-md text-xs whitespace-nowrap z-50"
                        style={{
                          backgroundColor: "var(--tw-surface-ai)",
                          color: "var(--tw-ai-ink)",
                          border: "1px solid var(--tw-border-strong)",
                          boxShadow: "var(--tw-shadow-sm)",
                        }}
                      >
                        {item.label}
                      </span>
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen flex">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:flex flex-col shrink-0 sticky top-0 h-screen transition-[width] duration-200 ${
          collapsed ? "w-[68px]" : "w-[248px]"
        }`}
        style={{
          backgroundColor: "var(--tw-surface)",
          borderRight: "1px solid var(--tw-border)",
        }}
      >
        <div
          className={`h-16 flex items-center shrink-0 ${
            collapsed ? "justify-center px-2" : "justify-between px-4"
          }`}
          style={{ borderBottom: "1px solid var(--tw-border)" }}
        >
          <Link
            href="/admin"
            className="flex items-center gap-2.5 min-w-0"
            title="TravelWise Intelligence Control Center"
          >
            <span
              className="w-8 h-8 rounded-md flex items-center justify-center shrink-0"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
              }}
            >
              <Compass size={17} strokeWidth={1.6} />
            </span>
            {!collapsed && (
              <span className="min-w-0">
                <span
                  className="block tw-font-display text-lg leading-none"
                  style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                >
                  TravelWise
                </span>
                <span
                  className="block text-[11px] mt-0.5 truncate"
                  style={{ color: "var(--tw-ink-muted)" }}
                >
                  Control Center
                </span>
              </span>
            )}
          </Link>

          {!collapsed && (
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label="Thu gọn thanh bên"
              className="p-1.5 rounded-md cursor-pointer"
              style={{ color: "var(--tw-ink-muted)" }}
            >
              <PanelLeftClose size={16} strokeWidth={1.5} />
            </button>
          )}
        </div>

        {collapsed && (
          <div className="flex justify-center pt-3">
            <button
              type="button"
              onClick={toggleCollapsed}
              aria-label="Mở rộng thanh bên"
              className="p-1.5 rounded-md cursor-pointer"
              style={{ color: "var(--tw-ink-muted)" }}
            >
              <PanelLeftOpen size={16} strokeWidth={1.5} />
            </button>
          </div>
        )}

        {renderSidebarLinks(collapsed)}

        <div
          className="p-3 shrink-0"
          style={{ borderTop: "1px solid var(--tw-border)" }}
        >
          <Link
            href="/"
            title={collapsed ? "Mở giao diện du khách" : undefined}
            className={`flex items-center h-9 rounded-md text-xs ${
              collapsed ? "justify-center px-2" : "gap-2 px-2.5"
            }`}
            style={{
              color: "var(--tw-ink-secondary)",
              backgroundColor: "var(--tw-surface-muted)",
            }}
          >
            <ExternalLink size={15} strokeWidth={1.5} />
            {!collapsed && <span className="truncate">Ứng dụng du khách</span>}
          </Link>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            aria-hidden="true"
            onClick={() => setMobileNavOpen(false)}
            className="fixed inset-0 bg-black/50"
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Menu quản trị"
            className="relative z-10 w-[264px] max-w-[85vw] h-full flex flex-col"
            style={{
              backgroundColor: "var(--tw-surface)",
              borderRight: "1px solid var(--tw-border-strong)",
            }}
          >
            <div
              className="h-16 px-4 flex items-center justify-between"
              style={{ borderBottom: "1px solid var(--tw-border)" }}
            >
              <Link href="/admin" className="flex items-center gap-2.5">
                <span
                  className="w-8 h-8 rounded-md flex items-center justify-center"
                  style={{
                    backgroundColor: "var(--tw-accent)",
                    color: "var(--tw-accent-ink)",
                  }}
                >
                  <Compass size={17} strokeWidth={1.6} />
                </span>
                <span
                  className="tw-font-display text-lg"
                  style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                >
                  TravelWise
                </span>
              </Link>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Đóng menu"
                className="p-1.5 rounded-md cursor-pointer"
                style={{ color: "var(--tw-ink-secondary)" }}
              >
                <X size={18} strokeWidth={1.5} />
              </button>
            </div>
            {renderSidebarLinks(false)}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Navigation */}
        <header
          className="sticky top-0 z-30 h-16 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3"
          style={{
            backgroundColor: "var(--tw-bg)",
            borderBottom: "1px solid var(--tw-border)",
          }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Mở thanh điều hướng"
              className="lg:hidden p-2 rounded-md cursor-pointer shrink-0"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink)",
              }}
            >
              <Menu size={17} strokeWidth={1.5} />
            </button>

            <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs min-w-0">
              <Link
                href="/admin"
                className="hidden sm:inline truncate"
                style={{ color: "var(--tw-ink-muted)" }}
              >
                TravelWise Admin
              </Link>
              <span className="hidden sm:inline" style={{ color: "var(--tw-ink-muted)" }}>
                /
              </span>
              <span className="hidden md:inline truncate" style={{ color: "var(--tw-ink-muted)" }}>
                {currentNavItem.group}
              </span>
              <span className="hidden md:inline" style={{ color: "var(--tw-ink-muted)" }}>
                /
              </span>
              <span
                className="truncate text-sm sm:text-xs"
                style={{ fontWeight: 500, color: "var(--tw-ink)" }}
              >
                {currentNavItem.item.label}
              </span>
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <form onSubmit={handleQuickSearch} className="hidden md:block relative">
              <Search
                size={15}
                strokeWidth={1.5}
                className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                style={{ color: "var(--tw-ink-muted)" }}
              />
              <input
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Tìm địa điểm"
                aria-label="Tìm nhanh địa điểm"
                className="h-9 w-52 lg:w-64 pl-9 pr-3 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                  color: "var(--tw-ink)",
                }}
              />
            </form>

            {/* Notifications */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                aria-label="Thông báo trạng thái dịch vụ"
                className="relative h-9 w-9 rounded-md flex items-center justify-center cursor-pointer"
                style={{
                  backgroundColor: "var(--tw-surface)",
                  border: "1px solid var(--tw-border)",
                  color: "var(--tw-ink-secondary)",
                }}
              >
                <Bell size={16} strokeWidth={1.5} />
                {degradedCount > 0 && (
                  <span
                    aria-hidden="true"
                    className="absolute top-2 right-2 w-1.5 h-1.5 rounded-full"
                    style={{ backgroundColor: "var(--tw-warning)" }}
                  />
                )}
              </button>

              {notifOpen && (
                <div
                  className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-lg p-3 z-50"
                  style={{
                    backgroundColor: "var(--tw-surface)",
                    border: "1px solid var(--tw-border-strong)",
                    boxShadow: "var(--tw-shadow-md)",
                  }}
                >
                  <div
                    className="flex items-center justify-between pb-2 mb-2"
                    style={{ borderBottom: "1px solid var(--tw-border)" }}
                  >
                    <span className="text-xs" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                      Giám sát dịch vụ thực tế
                    </span>
                    <Activity size={14} strokeWidth={1.5} style={{ color: "var(--tw-ink-muted)" }} />
                  </div>
                  <ul className="space-y-2.5">
                    {notices.length === 0 ? (
                      <li className="text-xs py-2" style={{ color: "var(--tw-ink-muted)" }}>
                        Đang kiểm tra trạng thái dịch vụ...
                      </li>
                    ) : (
                      notices.map((n) => (
                        <li key={n.label} className="flex items-start gap-2.5 text-xs">
                          <span
                            className="w-2 h-2 rounded-full mt-1.5 shrink-0"
                            style={{
                              backgroundColor: n.ok
                                ? "var(--tw-success)"
                                : "var(--tw-warning)",
                            }}
                          />
                          <div className="min-w-0">
                            <p style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
                              {n.label}
                            </p>
                            <p style={{ color: "var(--tw-ink-muted)" }}>{n.detail}</p>
                          </div>
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              )}
            </div>

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={
                theme === "light"
                  ? "Chuyển sang giao diện tối Midnight Navy"
                  : "Chuyển sang giao diện sáng Warm Ivory"
              }
              title={theme === "light" ? "Midnight Navy (Dark)" : "Warm Ivory (Light)"}
              className="h-9 px-2.5 rounded-md flex items-center gap-1.5 text-xs cursor-pointer"
              style={{
                backgroundColor: "var(--tw-surface)",
                border: "1px solid var(--tw-border)",
                color: "var(--tw-ink-secondary)",
              }}
            >
              {theme === "light" ? (
                <Moon size={15} strokeWidth={1.5} />
              ) : (
                <Sun size={15} strokeWidth={1.5} />
              )}
              <span className="hidden sm:inline">
                {theme === "light" ? "Tối" : "Sáng"}
              </span>
            </button>

            {/* Profile / Login */}
            <div className="relative" ref={profileRef}>
              {isAuthenticated && user ? (
                <button
                  type="button"
                  onClick={() => setProfileOpen((v) => !v)}
                  className="h-9 pl-1.5 pr-2.5 rounded-md flex items-center gap-2 cursor-pointer"
                  style={{
                    backgroundColor: "var(--tw-surface)",
                    border: "1px solid var(--tw-border)",
                    color: "var(--tw-ink)",
                  }}
                >
                  <span
                    className="w-6 h-6 rounded-md flex items-center justify-center text-xs shrink-0"
                    style={{
                      backgroundColor: "var(--tw-accent)",
                      color: "var(--tw-accent-ink)",
                      fontWeight: 500,
                    }}
                  >
                    {(user.full_name || user.email)[0].toUpperCase()}
                  </span>
                  <span className="hidden sm:inline text-xs max-w-[110px] truncate">
                    {user.full_name || user.email}
                  </span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setLoginModalOpen(true)}
                  className="h-9 px-3 rounded-md flex items-center gap-1.5 text-xs cursor-pointer"
                  style={{
                    backgroundColor: "var(--tw-accent)",
                    color: "var(--tw-accent-ink)",
                    fontWeight: 500,
                  }}
                >
                  <LogIn size={15} strokeWidth={1.5} />
                  <span>Đăng nhập</span>
                </button>
              )}

              {profileOpen && user && (
                <div
                  className="absolute right-0 mt-2 w-60 rounded-lg p-2 z-50"
                  style={{
                    backgroundColor: "var(--tw-surface)",
                    border: "1px solid var(--tw-border-strong)",
                    boxShadow: "var(--tw-shadow-md)",
                  }}
                >
                  <div
                    className="px-2.5 py-2 mb-1"
                    style={{ borderBottom: "1px solid var(--tw-border)" }}
                  >
                    <p
                      className="text-xs truncate"
                      style={{ fontWeight: 500, color: "var(--tw-ink)" }}
                    >
                      {user.full_name || "Quản trị viên"}
                    </p>
                    <p className="text-[11px] truncate" style={{ color: "var(--tw-ink-muted)" }}>
                      {user.email} · {user.role}
                    </p>
                  </div>
                  <Link
                    href="/admin/settings"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-md text-xs"
                    style={{ color: "var(--tw-ink-secondary)" }}
                  >
                    <Settings size={15} strokeWidth={1.5} />
                    <span>Cấu hình hệ thống</span>
                  </Link>
                  <Link
                    href="/"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-md text-xs"
                    style={{ color: "var(--tw-ink-secondary)" }}
                  >
                    <ExternalLink size={15} strokeWidth={1.5} />
                    <span>Mở giao diện du khách</span>
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      logout();
                    }}
                    className="w-full flex items-center gap-2 px-2.5 py-2 rounded-md text-xs cursor-pointer text-left"
                    style={{ color: "var(--tw-danger)" }}
                  >
                    <LogOut size={15} strokeWidth={1.5} />
                    <span>Đăng xuất</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Auth guidance bar (non-blocking) */}
        {!authLoading && !isAuthenticated && (
          <div
            className="px-4 sm:px-6 lg:px-8 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            style={{
              backgroundColor: "var(--tw-surface-sand)",
              borderBottom: "1px solid var(--tw-border)",
              color: "var(--tw-ink-secondary)",
            }}
          >
            <span>
              Bạn đang xem dữ liệu công khai. Đăng nhập tài khoản quản trị để tải danh sách người dùng, chuyến đi và thao tác ghi dữ liệu.
            </span>
            <button
              type="button"
              onClick={() => setLoginModalOpen(true)}
              className="px-3 py-1 rounded-md text-xs cursor-pointer"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              Đăng nhập quản trị
            </button>
          </div>
        )}

        {!authLoading && isAuthenticated && user && user.role !== "ADMIN" && (
          <div
            className="px-4 sm:px-6 lg:px-8 py-2 text-xs"
            style={{
              backgroundColor: "var(--tw-warning-tint)",
              borderBottom: "1px solid var(--tw-border)",
              color: "var(--tw-warning)",
            }}
          >
            Tài khoản hiện tại có vai trò {user.role}. Một số thao tác quản trị (phản hồi đánh giá, quản lý toàn bộ người dùng) yêu cầu quyền ADMIN.
          </div>
        )}

        {/* Main Workspace */}
        <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8 tw-enter">
          {children}
        </main>
      </div>

      {/* Inline Admin Login Modal */}
      <AdminModal
        open={loginModalOpen}
        title="Đăng nhập TravelWise Control Center"
        onClose={() => setLoginModalOpen(false)}
      >
        <form onSubmit={handleLoginSubmit} className="space-y-4">
          {loginError && (
            <div
              className="px-3 py-2 rounded-md text-xs"
              style={{
                backgroundColor: "var(--tw-danger-tint)",
                color: "var(--tw-danger)",
              }}
            >
              {loginError}
            </div>
          )}
          <div>
            <label
              htmlFor="admin-login-email"
              className="block text-xs mb-1.5"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Email
            </label>
            <input
              id="admin-login-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@travelwise.vn"
              className="w-full h-10 px-3 rounded-md text-sm"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>
          <div>
            <label
              htmlFor="admin-login-password"
              className="block text-xs mb-1.5"
              style={{ fontWeight: 500, color: "var(--tw-ink-secondary)" }}
            >
              Mật khẩu
            </label>
            <input
              id="admin-login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full h-10 px-3 rounded-md text-sm"
              style={{
                backgroundColor: "var(--tw-bg)",
                border: "1px solid var(--tw-border-strong)",
                color: "var(--tw-ink)",
              }}
            />
          </div>
          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setLoginModalOpen(false)}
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
              disabled={loginSubmitting}
              className="h-9 px-4 rounded-md text-xs cursor-pointer disabled:opacity-55"
              style={{
                backgroundColor: "var(--tw-accent)",
                color: "var(--tw-accent-ink)",
                fontWeight: 500,
              }}
            >
              {loginSubmitting ? "Đang xác thực..." : "Đăng nhập"}
            </button>
          </div>
        </form>
      </AdminModal>
    </div>
  );
}
