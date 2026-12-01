"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  BarChart3,
  Boxes,
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Settings,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/upload", label: "Upload Data", icon: UploadCloud },
  { href: "/analytics", label: "Sales Analytics", icon: BarChart3 },
  { href: "/products", label: "Products & Categories", icon: Package },
  { href: "/forecasts", label: "AI Demand Forecasting", icon: Sparkles },
  { href: "/inventory", label: "Inventory Management", icon: Boxes },
  { href: "/alerts", label: "Alerts & Recommendations", icon: AlertTriangle },
  { href: "/reports", label: "Reports", icon: FileSpreadsheet },
  { href: "/settings", label: "Settings & Profile", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, businesses, activeBusiness, setActiveBusinessId, activeStoreId, setActiveStoreId, logout, loading } =
    useAuth();

  useEffect(() => {
    if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
      import("@oddbird/popover-polyfill" as string).catch(() => {});
    }
  }, []);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    } else if (!loading && user && businesses.length === 0) {
      router.replace("/onboarding");
    }
  }, [loading, user, businesses, router]);

  if (loading || !user || !activeBusiness) {
    return (
      <div className="flex min-h-dvh items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }

  return (
    <div className="min-h-dvh bg-slate-50 lg:grid lg:grid-cols-[260px_1fr]">
      {/* Desktop Sidebar */}
      <aside className="hidden border-r border-slate-200 bg-white lg:flex lg:flex-col lg:justify-between">
        <div className="p-5">
          <Link href="/dashboard" className="flex items-center gap-2 text-lg font-bold text-slate-900">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">
              SR
            </span>
            SmartRetail AI
          </Link>
          <p className="mt-1 text-xs text-slate-500">Multi-tenant retail analyst</p>

          <nav aria-label="Primary" className="mt-6 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isCurrent = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isCurrent ? "page" : undefined}
                  className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-700 transition hover:bg-slate-100"
                >
                  <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-slate-200 p-4">
          <p className="truncate text-sm font-medium text-slate-900">{user.full_name}</p>
          <p className="truncate text-xs text-slate-500">{user.email}</p>
          <button
            type="button"
            onClick={() => {
              logout();
              router.push("/login");
            }}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut aria-hidden="true" className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        {/* Top Bar with Native Mobile Popover Nav */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur-xs sm:px-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 lg:hidden">
              <nav aria-label="Mobile Primary">
                <button
                  type="button"
                  popoverTarget="mobile-site-menu"
                  popoverTargetAction="toggle"
                  aria-controls="mobile-site-menu"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700"
                >
                  <Menu aria-hidden="true" className="h-4 w-4" />
                  <span>Menu</span>
                </button>
                <ul
                  id="mobile-site-menu"
                  popover="auto"
                  className="m-2 w-72 rounded-xl border border-slate-200 bg-white p-3 shadow-xl"
                >
                  {NAV_ITEMS.map((item) => (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        aria-current={pathname === item.href ? "page" : undefined}
                        className="block rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-100"
                      >
                        {item.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
              <span className="font-bold text-slate-900">SmartRetail AI</span>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2">
                <label htmlFor="shop-switcher" className="text-xs font-medium text-slate-500">
                  Shop
                </label>
                <select
                  id="shop-switcher"
                  value={activeBusiness.id}
                  onChange={(e) => setActiveBusinessId(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-800"
                >
                  {businesses.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.category})
                    </option>
                  ))}
                </select>
              </div>

              {activeBusiness.stores.length > 0 && (
                <div className="flex items-center gap-2">
                  <label htmlFor="branch-switcher" className="text-xs font-medium text-slate-500">
                    Branch
                  </label>
                  <select
                    id="branch-switcher"
                    value={activeStoreId || ""}
                    onChange={(e) => setActiveStoreId(e.target.value || null)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-700"
                  >
                    {activeBusiness.stores.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
              {activeBusiness.currency} · {activeBusiness.role}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
