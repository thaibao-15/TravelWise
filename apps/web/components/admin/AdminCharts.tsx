"use client";

import React, { useState } from "react";

export interface HorizontalBarDatum {
  label: string;
  value: number;
  secondaryLabel?: string;
}

export function HorizontalBarChart({
  data,
  unit = "",
  highlightTop = true,
  emptyLabel = "Chưa có dữ liệu biểu đồ",
}: {
  data: HorizontalBarDatum[];
  unit?: string;
  highlightTop?: boolean;
  emptyLabel?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return (
      <p className="py-8 text-center text-xs" style={{ color: "var(--tw-ink-muted)" }}>
        {emptyLabel}
      </p>
    );
  }

  const maxVal = Math.max(...data.map((d) => d.value), 1);

  return (
    <div className="space-y-3" role="list">
      {data.map((item, idx) => {
        const pct = Math.max(2, Math.round((item.value / maxVal) * 100));
        const isPrimary = highlightTop && idx === 0;
        const isHovered = hoveredIdx === idx;
        return (
          <div
            key={`${item.label}-${idx}`}
            role="listitem"
            onMouseEnter={() => setHoveredIdx(idx)}
            onMouseLeave={() => setHoveredIdx(null)}
            className="group"
          >
            <div className="flex items-baseline justify-between gap-3 text-[13px] mb-1.5">
              <span
                className="truncate"
                style={{
                  fontWeight: isPrimary || isHovered ? 500 : 400,
                  color: "var(--tw-ink)",
                }}
              >
                {item.label}
              </span>
              <span
                className="tw-tabular tw-font-mono text-xs shrink-0"
                style={{ color: "var(--tw-ink-secondary)" }}
              >
                {item.value.toLocaleString("vi-VN")}
                {unit ? ` ${unit}` : ""}
                {item.secondaryLabel ? ` · ${item.secondaryLabel}` : ""}
              </span>
            </div>
            <div
              className="h-2 w-full rounded-sm overflow-hidden"
              style={{ backgroundColor: "var(--tw-surface-muted)" }}
            >
              <div
                className="h-full rounded-sm transition-transform duration-200 origin-left"
                style={{
                  width: `${pct}%`,
                  backgroundColor: isPrimary
                    ? "var(--tw-accent)"
                    : isHovered
                    ? "var(--tw-gold)"
                    : "var(--tw-ink-muted)",
                  opacity: isPrimary || isHovered ? 1 : 0.65,
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export interface TimelinePoint {
  label: string;
  value: number;
}

export function TimelineAreaChart({
  points,
  height = 180,
  emptyLabel = "Chưa đủ mốc thời gian để dựng biểu đồ",
}: {
  points: TimelinePoint[];
  height?: number;
  emptyLabel?: string;
}) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <p className="py-10 text-center text-xs" style={{ color: "var(--tw-ink-muted)" }}>
        {emptyLabel}
      </p>
    );
  }

  const width = 560;
  const padX = 20;
  const padTop = 18;
  const padBottom = 26;
  const chartW = width - padX * 2;
  const chartH = height - padTop - padBottom;
  const maxVal = Math.max(...points.map((p) => p.value), 1);

  const coords = points.map((p, idx) => {
    const x =
      points.length === 1
        ? padX + chartW / 2
        : padX + (idx / (points.length - 1)) * chartW;
    const y = padTop + chartH - (p.value / maxVal) * chartH;
    return { x, y, ...p };
  });

  const linePath = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(" ");

  const areaPath =
    coords.length > 0
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(padTop + chartH).toFixed(
          1
        )} L ${coords[0].x.toFixed(1)} ${(padTop + chartH).toFixed(1)} Z`
      : "";

  const activePoint = activeIdx !== null ? coords[activeIdx] : coords[coords.length - 1];

  return (
    <div>
      <div className="flex items-baseline justify-between mb-2 text-xs">
        <span style={{ color: "var(--tw-ink-muted)" }}>
          {activePoint ? activePoint.label : ""}
        </span>
        <span
          className="tw-tabular tw-font-mono"
          style={{ fontWeight: 500, color: "var(--tw-accent)" }}
        >
          {activePoint ? `${activePoint.value.toLocaleString("vi-VN")} bản ghi` : ""}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto overflow-visible"
        role="img"
        aria-label="Biểu đồ xu hướng theo thời gian"
      >
        {[0, 0.5, 1].map((step) => {
          const y = padTop + chartH * (1 - step);
          return (
            <line
              key={step}
              x1={padX}
              x2={width - padX}
              y1={y}
              y2={y}
              stroke="var(--tw-border)"
              strokeDasharray="3 3"
            />
          );
        })}

        {areaPath && (
          <path d={areaPath} fill="var(--tw-accent-tint)" opacity={0.85} />
        )}
        {linePath && (
          <path
            d={linePath}
            fill="none"
            stroke="var(--tw-accent)"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}

        {coords.map((c, idx) => {
          const isSelected = activeIdx === idx;
          return (
            <g key={c.label}>
              <circle
                cx={c.x}
                cy={c.y}
                r={isSelected ? 5 : 3}
                fill={isSelected ? "var(--tw-gold)" : "var(--tw-accent)"}
                stroke="var(--tw-surface)"
                strokeWidth="1.5"
              />
              <circle
                cx={c.x}
                cy={c.y}
                r={14}
                fill="transparent"
                className="cursor-pointer"
                onMouseEnter={() => setActiveIdx(idx)}
                onMouseLeave={() => setActiveIdx(null)}
              />
              {(idx === 0 ||
                idx === coords.length - 1 ||
                (coords.length >= 5 && idx === Math.floor(coords.length / 2))) && (
                <text
                  x={c.x}
                  y={height - 6}
                  textAnchor="middle"
                  fontSize="10.5"
                  fill="var(--tw-ink-muted)"
                  className="tw-font-mono"
                >
                  {c.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export interface SegmentedDatum {
  label: string;
  value: number;
  tone: "accent" | "gold" | "success" | "warning" | "muted";
}

export function SegmentedBar({ segments }: { segments: SegmentedDatum[] }) {
  const total = segments.reduce((acc, s) => acc + s.value, 0);
  if (total === 0) {
    return (
      <p className="text-xs py-4" style={{ color: "var(--tw-ink-muted)" }}>
        Chưa có dữ liệu phân bổ
      </p>
    );
  }

  const colorMap: Record<SegmentedDatum["tone"], string> = {
    accent: "var(--tw-accent)",
    gold: "var(--tw-gold)",
    success: "var(--tw-success)",
    warning: "var(--tw-warning)",
    muted: "var(--tw-ink-muted)",
  };

  return (
    <div>
      <div
        className="h-3 w-full rounded-sm overflow-hidden flex gap-px"
        style={{ backgroundColor: "var(--tw-surface-muted)" }}
      >
        {segments.map((seg) => {
          const widthPct = (seg.value / total) * 100;
          if (widthPct <= 0) return null;
          return (
            <div
              key={seg.label}
              title={`${seg.label}: ${seg.value}`}
              style={{
                width: `${widthPct}%`,
                backgroundColor: colorMap[seg.tone],
              }}
            />
          );
        })}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs">
        {segments.map((seg) => (
          <div key={seg.label} className="flex items-center gap-2">
            <span
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: colorMap[seg.tone] }}
            />
            <span style={{ color: "var(--tw-ink-secondary)" }}>{seg.label}</span>
            <span
              className="tw-tabular tw-font-mono"
              style={{ fontWeight: 500, color: "var(--tw-ink)" }}
            >
              {seg.value} ({Math.round((seg.value / total) * 100)}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
