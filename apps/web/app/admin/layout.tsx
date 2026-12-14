import type { Metadata } from "next";
import { Inter, Newsreader } from "next/font/google";
import "./admin.css";
import { AdminThemeProvider } from "@/components/admin/AdminThemeProvider";
import { AdminShell } from "@/components/admin/AdminShell";

const adminSans = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-admin-sans",
});

const adminDisplay = Newsreader({
  subsets: ["latin", "vietnamese"],
  variable: "--font-admin-display",
});

export const metadata: Metadata = {
  title: "TravelWise Control Center",
  description: "Trung tâm điều hành dữ liệu du lịch và nền tảng AI TravelWise.",
};

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div
      className={`${adminSans.variable} ${adminDisplay.variable}`}
    >
      <AdminThemeProvider>
        <AdminShell>{children}</AdminShell>
      </AdminThemeProvider>
    </div>
  );
}
