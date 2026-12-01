"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { KpiCard } from "@/components/KpiCard";
import { CategoryChart, SalesTrendChart } from "@/components/Charts";
import { apiFetch, formatCurrency } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface DashboardData {
  kpis: {
    total_revenue: number;
    total_orders: number;
    total_products: number;
    units_sold: number;
    has_cost_data: boolean;
    gross_profit: number | null;
  };
  best_sellers: {
    product_id: string;
    product_name: string;
    category: string;
    units_sold: number;
    revenue: number;
    current_stock: number | null;
  }[];
  slow_movers: {
    product_id: string;
    product_name: string;
    category: string;
    units_sold: number;
    revenue: number;
    current_stock: number | null;
  }[];
  sales_trend: { date: string; revenue: number; units: number; orders: number }[];
  category_performance: { category: string; revenue: number; units_sold: number; product_count: number }[];
  insights: { type: string; severity: string; title: string; description: string }[];
}

export default function DashboardPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [preset, setPreset] = useState("all");
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !activeBusiness) return;
    const params = new URLSearchParams({ preset });
    if (activeStoreId) params.set("store_id", activeStoreId);
    apiFetch<DashboardData>(`/analytics/dashboard?${params.toString()}`, {}, { token, businessId: activeBusiness.id })
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard"));
  }, [token, activeBusiness, activeStoreId, preset]);

  if (!activeBusiness) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{activeBusiness.name} Dashboard</h1>
          <p className="text-sm text-slate-600">Real-time retail performance and automated analyst recommendations.</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {[
            { id: "today", label: "Today" },
            { id: "7d", label: "Last 7 days" },
            { id: "30d", label: "Last 30 days" },
            { id: "90d", label: "Last 3 months" },
            { id: "all", label: "All time" },
          ].map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPreset(p.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                preset === p.id
                  ? "bg-blue-600 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {p.label}
            </button>
          ))}
          <Link
            href="/upload"
            className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
          >
            + Upload CSV / Excel
          </Link>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Revenue"
          value={formatCurrency(data?.kpis.total_revenue ?? 0, activeBusiness.currency)}
          hint={
            data?.kpis.has_cost_data && data.kpis.gross_profit !== null
              ? `Gross profit: ${formatCurrency(data.kpis.gross_profit, activeBusiness.currency)}`
              : "Map cost price to compute profit"
          }
        />
        <KpiCard label="Total Orders" value={String(data?.kpis.total_orders ?? 0)} hint="Imported sales batches / bills" />
        <KpiCard label="Units Sold" value={String(data?.kpis.units_sold ?? 0)} hint="Total SKU quantity moved" />
        <KpiCard label="Catalogue Products" value={String(data?.kpis.total_products ?? 0)} hint="Active SKUs in shop" />
      </div>

      {/* Data-driven Insights */}
      {data && data.insights.length > 0 && (
        <section aria-labelledby="insights-heading" className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 id="insights-heading" className="text-base font-semibold text-slate-900">
            Smart Analyst Recommendations
          </h2>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {data.insights.map((ins, i) => (
              <div
                key={`${ins.type}-${i}`}
                className={`rounded-lg border p-3.5 text-sm ${
                  ins.severity === "warning"
                    ? "border-amber-200 bg-amber-50 text-amber-950"
                    : "border-blue-100 bg-blue-50/70 text-slate-800"
                }`}
              >
                <p className="font-semibold">{ins.title}</p>
                <p className="mt-1 text-xs opacity-90">{ins.description}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Sales Trend</h2>
          <SalesTrendChart data={data?.sales_trend ?? []} currency={activeBusiness.currency} />
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Category Performance</h2>
          <CategoryChart data={data?.category_performance ?? []} />
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <h2 id="best-sellers-cap" className="text-base font-semibold text-slate-900">
            Best Sellers
          </h2>
          <div tabIndex={0} role="region" aria-labelledby="best-sellers-cap" className="sr-table-wrapper">
            <table className="sr-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Category</th>
                  <th>Units</th>
                  <th>Revenue</th>
                </tr>
              </thead>
              <tbody>
                {(data?.best_sellers ?? []).map((p) => (
                  <tr key={p.product_id}>
                    <th>{p.product_name}</th>
                    <td data-label="Category">{p.category}</td>
                    <td data-label="Units">{p.units_sold}</td>
                    <td data-label="Revenue">{formatCurrency(p.revenue, activeBusiness.currency)}</td>
                  </tr>
                ))}
                {(data?.best_sellers ?? []).length === 0 && (
                  <tr>
                    <td colSpan={4} className="text-center text-slate-500">
                      No sales data yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="space-y-3">
          <h2 id="slow-movers-cap" className="text-base font-semibold text-slate-900">
            Slow Movers
          </h2>
          <div tabIndex={0} role="region" aria-labelledby="slow-movers-cap" className="sr-table-wrapper">
            <table className="sr-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Category</th>
                  <th>Units</th>
                  <th>Stock</th>
                </tr>
              </thead>
              <tbody>
                {(data?.slow_movers ?? []).map((p) => (
                  <tr key={p.product_id}>
                    <th>{p.product_name}</th>
                    <td data-label="Category">{p.category}</td>
                    <td data-label="Units">{p.units_sold}</td>
                    <td data-label="Stock">{p.current_stock ?? "—"}</td>
                  </tr>
                ))}
                {(data?.slow_movers ?? []).length === 0 && (
                  <tr>
                    <td colSpan={4} className="text-center text-slate-500">
                      No product data yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
