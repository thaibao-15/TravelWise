"use client";

import React, { useEffect } from "react";
import { AlertCircle, Info, X } from "lucide-react";

export function AdminPageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <header
      className="flex flex-col gap-3 pb-6 mb-7 sm:flex-row sm:items-end sm:justify-between"
      style={{ borderBottom: "1px solid var(--tw-border)" }}
    >
      <div className="min-w-0">
        <h1
          className="tw-font-display text-2xl sm:text-[2rem] leading-tight tracking-tight"
          style={{ fontWeight: 500, color: "var(--tw-ink)" }}
        >
          {title}
        </h1>
        {subtitle && (
          <p
            className="mt-1.5 text-sm leading-relaxed max-w-2xl"
            style={{ color: "var(--tw-ink-secondary)" }}
          >
            {subtitle}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>
      )}
    </header>
  );
}

export interface LedgerMetricItem {
  label: string;
  value: string | number;
  note?: string;
  tone?: "default" | "accent" | "gold" | "success" | "warning";
}

export function MetricLedger({ items }: { items: LedgerMetricItem[] }) {
  return (
    <dl
      className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 rounded-lg overflow-hidden"
      style={{
        backgroundColor: "var(--tw-surface)",
        border: "1px solid var(--tw-border)",
      }}
    >
      {items.map((item, idx) => {
        const valueColor =
          item.tone === "accent"
            ? "var(--tw-accent)"
            : item.tone === "gold"
            ? "var(--tw-gold)"
            : item.tone === "success"
            ? "var(--tw-success)"
            : item.tone === "warning"
            ? "var(--tw-warning)"
            : "var(--tw-ink)";

        return (
          <div
            key={item.label}
            className="px-4 py-4 flex flex-col justify-between gap-2"
            style={{
              borderRight:
                idx < items.length - 1 ? "1px solid var(--tw-border)" : "none",
              borderBottom: "1px solid var(--tw-border)",
            }}
          >
            <dt
              className="text-[13px] leading-snug"
              style={{ fontWeight: 500, color: "var(--tw-ink-muted)" }}
            >
              {item.label}
            </dt>
            <div>
              <dd
                className="tw-tabular tw-font-display text-2xl leading-none"
                style={{ fontWeight: 500, color: valueColor }}
              >
                {item.value}
              </dd>
              {item.note && (
                <p
                  className="mt-1.5 text-xs truncate"
                  style={{ color: "var(--tw-ink-muted)" }}
                >
                  {item.note}
                </p>
              )}
            </div>
          </div>
        );
      })}
    </dl>
  );
}

export function StatusBadge({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "neutral" | "success" | "warning" | "danger" | "accent" | "gold";
}) {
  const styles: Record<string, { bg: string; fg: string; dot: string }> = {
    neutral: {
      bg: "var(--tw-surface-muted)",
      fg: "var(--tw-ink-secondary)",
      dot: "var(--tw-ink-muted)",
    },
    success: {
      bg: "var(--tw-success-tint)",
      fg: "var(--tw-success)",
      dot: "var(--tw-success)",
    },
    warning: {
      bg: "var(--tw-warning-tint)",
      fg: "var(--tw-warning)",
      dot: "var(--tw-warning)",
    },
    danger: {
      bg: "var(--tw-danger-tint)",
      fg: "var(--tw-danger)",
      dot: "var(--tw-danger)",
    },
    accent: {
      bg: "var(--tw-accent-tint)",
      fg: "var(--tw-accent)",
      dot: "var(--tw-accent)",
    },
    gold: {
      bg: "var(--tw-gold-tint)",
      fg: "var(--tw-gold)",
      dot: "var(--tw-gold)",
    },
  };

  const s = styles[tone] ?? styles.neutral;

  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs whitespace-nowrap"
      style={{
        backgroundColor: s.bg,
        color: s.fg,
        fontWeight: 500,
      }}
    >
      <span
        aria-hidden="true"
        className="w-1.5 h-1.5 rounded-full shrink-0"
        style={{ backgroundColor: s.dot }}
      />
      <span>{label}</span>
    </span>
  );
}

export function DataSlotNotice({
  title,
  detail,
}: {
  title: string;
  detail: string;
}) {
  return (
    <div
      className="flex items-start gap-3 px-4 py-3.5 rounded-lg text-sm"
      style={{
        border: "1px dashed var(--tw-border-strong)",
        backgroundColor: "var(--tw-surface-muted)",
        color: "var(--tw-ink-secondary)",
      }}
    >
      <Info
        size={17}
        strokeWidth={1.5}
        className="mt-0.5 shrink-0"
        style={{ color: "var(--tw-ink-muted)" }}
      />
      <div className="min-w-0">
        <p className="text-[13px]" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
          {title}
        </p>
        <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--tw-ink-muted)" }}>
          {detail}
        </p>
      </div>
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-3 rounded-lg text-sm"
      style={{
        backgroundColor: "var(--tw-danger-tint)",
        border: "1px solid var(--tw-danger)",
        color: "var(--tw-danger)",
      }}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <AlertCircle size={17} strokeWidth={1.5} className="mt-0.5 shrink-0" />
        <span className="leading-relaxed">{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-3 py-1.5 rounded-md text-xs shrink-0 cursor-pointer"
          style={{
            backgroundColor: "var(--tw-surface)",
            color: "var(--tw-ink)",
            border: "1px solid var(--tw-border-strong)",
            fontWeight: 500,
          }}
        >
          Thử lại
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div
      className="flex flex-col items-center justify-center text-center px-6 py-12 rounded-lg"
      style={{
        backgroundColor: "var(--tw-surface)",
        border: "1px solid var(--tw-border)",
      }}
    >
      <div
        className="w-10 h-10 rounded-lg flex items-center justify-center mb-3"
        style={{
          backgroundColor: "var(--tw-surface-muted)",
          color: "var(--tw-ink-muted)",
        }}
      >
        {icon}
      </div>
      <p className="text-sm" style={{ fontWeight: 500, color: "var(--tw-ink)" }}>
        {title}
      </p>
      <p
        className="mt-1 text-xs max-w-sm leading-relaxed"
        style={{ color: "var(--tw-ink-muted)" }}
      >
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function SkeletonBlock({ className = "h-24 w-full" }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`rounded-lg animate-pulse ${className}`}
      style={{ backgroundColor: "var(--tw-surface-muted)" }}
    />
  );
}

export function SlideOverDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-black/45 transition-opacity"
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative z-10 w-full max-w-xl h-full overflow-y-auto flex flex-col"
        style={{
          backgroundColor: "var(--tw-surface)",
          borderLeft: "1px solid var(--tw-border-strong)",
          boxShadow: "var(--tw-shadow-md)",
        }}
      >
        <div
          className="sticky top-0 z-10 flex items-start justify-between gap-4 px-6 py-4"
          style={{
            backgroundColor: "var(--tw-surface)",
            borderBottom: "1px solid var(--tw-border)",
          }}
        >
          <div className="min-w-0">
            <h2
              className="tw-font-display text-xl truncate"
              style={{ fontWeight: 500, color: "var(--tw-ink)" }}
            >
              {title}
            </h2>
            {subtitle && (
              <p className="mt-0.5 text-xs truncate" style={{ color: "var(--tw-ink-muted)" }}>
                {subtitle}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng bảng chi tiết"
            className="p-2 rounded-md cursor-pointer shrink-0"
            style={{
              color: "var(--tw-ink-secondary)",
              backgroundColor: "var(--tw-surface-muted)",
            }}
          >
            <X size={17} strokeWidth={1.5} />
          </button>
        </div>
        <div className="p-6 flex-1">{children}</div>
      </aside>
    </div>
  );
}

export function AdminModal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-black/50"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative z-10 w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-lg"
        style={{
          backgroundColor: "var(--tw-surface)",
          border: "1px solid var(--tw-border-strong)",
          boxShadow: "var(--tw-shadow-md)",
        }}
      >
        <div
          className="flex items-center justify-between px-5 py-4"
          style={{ borderBottom: "1px solid var(--tw-border)" }}
        >
          <h2
            className="tw-font-display text-lg"
            style={{ fontWeight: 500, color: "var(--tw-ink)" }}
          >
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại"
            className="p-1.5 rounded-md cursor-pointer"
            style={{
              color: "var(--tw-ink-secondary)",
              backgroundColor: "var(--tw-surface-muted)",
            }}
          >
            <X size={16} strokeWidth={1.5} />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}
