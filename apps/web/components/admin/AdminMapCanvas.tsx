"use client";

import dynamic from "next/dynamic";
import type { TravelMapProps } from "@/components/map/TravelMap";

const DynamicTravelMap = dynamic(
  () => import("@/components/map/TravelMap").then((m) => m.TravelMap),
  {
    ssr: false,
    loading: () => (
      <div
        className="w-full h-full flex items-center justify-center text-xs"
        style={{
          backgroundColor: "var(--tw-surface-muted)",
          color: "var(--tw-ink-muted)",
        }}
      >
        Đang tải bản đồ địa lý...
      </div>
    ),
  }
);

export function AdminMapCanvas(props: TravelMapProps) {
  return <DynamicTravelMap {...props} />;
}
