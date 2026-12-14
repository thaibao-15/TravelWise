"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ExternalLink,
  Moon,
  RefreshCw,
  Server,
  Shield,
  Sun,
} from "lucide-react";
import { useAuthContext } from "@/context/AuthContext";
import { API_BASE_URL } from "@/lib/constants";
import { adminService } from "@/services/admin.service";
import { useAdminTheme } from "@/components/admin/AdminThemeProvider";
import {
  AdminPageHeader,
  StatusBadge,
} from "@/components/admin/AdminPrimitives";

interface EndpointProbe {
  name: string;
  path: string;
  ok: boolean;
  latencyMs: number;
  note: string;
}

const TOKEN_SWATCHES = [
  { name: "Warm Ivory Paper", hex: "#F7F5F0", token: "--tw-bg (Light)" },
  { name: "Sand Beige", hex: "#EAE4D7", token: "--tw-surface-sand" },
  { name: "Deep Forest Green", hex: "#1B3A2D", token: "--tw-accent (Light)" },
  { name: "Midnight Navy", hex: "#0C1422", token: "--tw-bg / AI Console" },
  { name: "Forest Sage", hex: "#52A37E", token: "--tw-accent (Dark)" },
  { name: "Muted Gold", hex: "#A88446", token: "--tw-gold" },
];

export default function AdminSettingsPage() {
  const { theme, setTheme } = useAdminTheme();
  const { user, isAuthenticated } = useAuthContext();
  const [probes, setProbes] = useState<EndpointProbe[]>([]);
  const [checking, setChecking] = useState(false);

  const checkEndpoints = useCallback(async () => {
    setChecking(true);
    const items: EndpointProbe[] = [];

    const testOne = async (
      name: string,
      path: string,
      fn: () => Promise<string>
    ) => {
      const start = performance.now();
      try {
        const note = await fn();
        items.push({
          name,
          path,
          ok: true,
          latencyMs: Math.round(performance.now() - start),
          note,
        });
      } catch (err) {
        items.push({
          name,
          path,
          ok: false,
          latencyMs: Math.round(performance.now() - start),
          note: err instanceof Error ? err.message : "Không thể kết nối",
        });
      }
    };

    await testOne("Categories API", "/api/v1/categories/", async () => {
      const res = await adminService.listCategories();
      return `${res.length} danh mục`;
    });
    await testOne("LiveKit Status", "/api/v1/livekit/status", async () => {
      const res = await adminService.getLiveKitStatus();
      return res.is_configured ? `Configured (${res.agent_name})` : "Chưa cấu hình";
    });
    await testOne("Blaze TTS Status", "/api/v1/tts/status", async () => {
      const res = await adminService.getTTSStatus();
      return res.is_configured ? `${res.model} · ${res.speaker_id}` : "Chưa cấu hình";
    });
    await testOne("Blaze STT Status", "/api/v1/stt/status", async () => {
      const res = await adminService.getSTTStatus();
      return res.is_configured ? `${res.model} (${res.language})` : "Chưa cấu hình";
    });

    setProbes(items);
    setChecking(false);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void checkEndpoints();
    });
    return () => {
      active = false;
    };
  }, [checkEndpoints]);

  return (
    <div>
      <AdminPageHeader
        title="Cấu hình Hệ thống"
        subtitle="Thiết lập giao diện TravelWise Control Center, kiểm tra kết nối FastAPI backend và quản lý phiên đăng nhập."
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mb-6">
        {/* Left: Theme & Design Tokens */}
        <section
          className="lg:col-span-6 rounded-lg p-5"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <h2 className="text-base mb-1" style={{ fontWeight: 500 }}>
            Chế độ hiển thị & Hệ màu TravelWise
          </h2>
          <p className="text-xs mb-4" style={{ color: "var(--tw-ink-muted)" }}>
            Hỗ trợ chuyển đổi tức thì giữa Warm Ivory ban ngày và Midnight Navy ban đêm.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-5">
            <button
              type="button"
              onClick={() => setTheme("light")}
              className="text-left p-4 rounded-lg cursor-pointer transition-colors"
              style={{
                backgroundColor: "#F7F5F0",
                color: "#141E19",
                border:
                  theme === "light"
                    ? "2px solid var(--tw-accent)"
                    : "1px solid rgba(20,30,25,0.14)",
              }}
            >
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-2 text-sm" style={{ fontWeight: 500 }}>
                  <Sun size={15} strokeWidth={1.6} />
                  Light Mode
                </span>
                {theme === "light" && <CheckCircle2 size={15} strokeWidth={1.8} style={{ color: "#1B3A2D" }} />}
              </div>
              <p className="mt-1 text-xs" style={{ color: "#3E4D46" }}>
                Warm Ivory + Deep Forest Green + Muted Gold
              </p>
            </button>

            <button
              type="button"
              onClick={() => setTheme("dark")}
              className="text-left p-4 rounded-lg cursor-pointer transition-colors"
              style={{
                backgroundColor: "#0C1422",
                color: "#F2EFE9",
                border:
                  theme === "dark"
                    ? "2px solid var(--tw-gold)"
                    : "1px solid rgba(255,255,255,0.14)",
              }}
            >
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-2 text-sm" style={{ fontWeight: 500 }}>
                  <Moon size={15} strokeWidth={1.6} />
                  Dark Mode
                </span>
                {theme === "dark" && <CheckCircle2 size={15} strokeWidth={1.8} style={{ color: "#CCA86B" }} />}
              </div>
              <p className="mt-1 text-xs" style={{ color: "#B9C4D2" }}>
                Midnight Navy + Forest Sage + Muted Gold
              </p>
            </button>
          </div>

          <h3 className="text-xs mb-2.5" style={{ color: "var(--tw-ink-muted)", fontWeight: 500 }}>
            Design Tokens chính thức
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
            {TOKEN_SWATCHES.map((swatch) => (
              <div
                key={swatch.name}
                className="flex items-center gap-2.5 p-2 rounded-md"
                style={{
                  backgroundColor: "var(--tw-bg)",
                  border: "1px solid var(--tw-border)",
                }}
              >
                <span
                  className="w-6 h-6 rounded shrink-0"
                  style={{
                    backgroundColor: swatch.hex,
                    border: "1px solid var(--tw-border-strong)",
                  }}
                />
                <div className="min-w-0">
                  <p className="text-xs truncate" style={{ fontWeight: 500 }}>
                    {swatch.name}
                  </p>
                  <p className="text-[10px] tw-font-mono truncate" style={{ color: "var(--tw-ink-muted)" }}>
                    {swatch.hex}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Right: Auth Identity & Quick Traveler Links */}
        <section
          className="lg:col-span-6 rounded-lg p-5 flex flex-col justify-between"
          style={{
            backgroundColor: "var(--tw-surface)",
            border: "1px solid var(--tw-border)",
          }}
        >
          <div>
            <div className="flex items-center gap-2 mb-3">
              <Shield size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
              <h2 className="text-base" style={{ fontWeight: 500 }}>
                Phiên xác thực & Phân quyền
              </h2>
            </div>

            <dl className="divide-y text-sm mb-5" style={{ borderColor: "var(--tw-border)" }}>
              <div className="py-2.5 flex justify-between gap-3">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Trạng thái đăng nhập</dt>
                <dd>
                  <StatusBadge
                    label={isAuthenticated ? "Đã xác thực JWT" : "Chưa đăng nhập"}
                    tone={isAuthenticated ? "success" : "warning"}
                  />
                </dd>
              </div>
              <div className="py-2.5 flex justify-between gap-3">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Tài khoản</dt>
                <dd className="tw-font-mono text-xs">{user?.email ?? "—"}</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-3">
                <dt style={{ color: "var(--tw-ink-muted)" }}>Vai trò</dt>
                <dd className="tw-font-mono text-xs">{user?.role ?? "Guest"}</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-3">
                <dt style={{ color: "var(--tw-ink-muted)" }}>API Base URL</dt>
                <dd className="tw-font-mono text-xs">{API_BASE_URL}</dd>
              </div>
            </dl>
          </div>

          <div className="pt-4" style={{ borderTop: "1px solid var(--tw-border)" }}>
            <p className="text-xs mb-2.5" style={{ color: "var(--tw-ink-muted)" }}>
              Liên kết ứng dụng phía du khách (giữ nguyên toàn bộ routing hiện có)
            </p>
            <div className="flex flex-wrap gap-2">
              <Link
                href="/"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface-muted)",
                  color: "var(--tw-ink)",
                }}
              >
                Trang chủ
                <ExternalLink size={12} strokeWidth={1.5} />
              </Link>
              <Link
                href="/chat"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface-muted)",
                  color: "var(--tw-ink)",
                }}
              >
                Chat Box AI
                <ExternalLink size={12} strokeWidth={1.5} />
              </Link>
              <Link
                href="/voice-guide"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs"
                style={{
                  backgroundColor: "var(--tw-surface-muted)",
                  color: "var(--tw-ink)",
                }}
              >
                Voice Guide
                <ExternalLink size={12} strokeWidth={1.5} />
              </Link>
            </div>
          </div>
        </section>
      </div>

      {/* Live Endpoint Diagnostics */}
      <section
        className="rounded-lg overflow-hidden"
        style={{
          backgroundColor: "var(--tw-surface)",
          border: "1px solid var(--tw-border)",
        }}
      >
        <div className="px-5 py-4 flex items-center justify-between gap-3" style={{ borderBottom: "1px solid var(--tw-border)" }}>
          <div className="flex items-center gap-2">
            <Server size={16} strokeWidth={1.5} style={{ color: "var(--tw-accent)" }} />
            <h2 className="text-base" style={{ fontWeight: 500 }}>
              Kiểm tra kết nối Endpoint Backend
            </h2>
          </div>
          <button
            type="button"
            onClick={() => void checkEndpoints()}
            disabled={checking}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs cursor-pointer disabled:opacity-50"
            style={{
              backgroundColor: "var(--tw-surface-muted)",
              color: "var(--tw-ink)",
            }}
          >
            <RefreshCw size={13} strokeWidth={1.5} />
            {checking ? "Đang kiểm tra..." : "Kiểm tra lại"}
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="tw-table">
            <thead>
              <tr>
                <th>Dịch vụ</th>
                <th>Endpoint</th>
                <th>Trạng thái</th>
                <th>Phản hồi</th>
                <th className="text-right">Độ trễ</th>
              </tr>
            </thead>
            <tbody>
              {probes.map((p) => (
                <tr key={p.path}>
                  <td style={{ fontWeight: 500 }}>{p.name}</td>
                  <td className="tw-font-mono text-xs" style={{ color: "var(--tw-ink-muted)" }}>
                    {p.path}
                  </td>
                  <td>
                    <StatusBadge
                      label={p.ok ? "Kết nối tốt" : "Lỗi"}
                      tone={p.ok ? "success" : "danger"}
                    />
                  </td>
                  <td className="text-xs" style={{ color: "var(--tw-ink-secondary)" }}>
                    {p.note}
                  </td>
                  <td className="text-right tw-font-mono tw-tabular text-xs">
                    {p.latencyMs} ms
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
