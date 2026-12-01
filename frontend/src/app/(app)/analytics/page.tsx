"use client";

import React, { useEffect, useState } from "react";
import { CategoryChart, SalesTrendChart } from "@/components/Charts";
import { apiFetch, formatCurrency } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function AnalyticsPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [category, setCategory] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [data, setData] = useState<{
    sales_trend: { date: string; revenue: number; units: number; orders: number }[];
    category_performance: { category: string; revenue: number; units_sold: number; product_count: number }[];
    best_sellers: { product_id: string; product_name: string; category: string; units_sold: number; revenue: number }[];
  } | null>(null);

  useEffect(() => {
    if (!token || !activeBusiness) return;
    apiFetch<string[]>("/products/categories", {}, { token, businessId: activeBusiness.id })
      .then(setCategories)
      .catch(() => {});
  }, [token, activeBusiness]);

  useEffect(() => {
    if (!token || !activeBusiness) return;
    const params = new URLSearchParams();
    if (activeStoreId) params.set("store_id", activeStoreId);
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    if (category) params.set("category", category);

    apiFetch<typeof data>(`/analytics/dashboard?${params.toString()}`, {}, { token, businessId: activeBusiness.id })
      .then(setData)
      .catch(() => {});
  }, [token, activeBusiness, activeStoreId, startDate, endDate, category]);

  if (!activeBusiness) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Sales Analytics</h1>
        <p className="text-sm text-slate-600">Filter performance by custom date range and product category.</p>
      </div>

      <div className="flex flex-wrap items-end gap-4 rounded-xl border border-slate-200 bg-white p-4">
        <div>
          <label htmlFor="start-date" className="block text-xs font-medium text-slate-700">
            Start date
          </label>
          <input
            id="start-date"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label htmlFor="end-date" className="block text-xs font-medium text-slate-700">
            End date
          </label>
          <input
            id="end-date"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label htmlFor="cat-filter" className="block text-xs font-medium text-slate-700">
            Category
          </label>
          <select
            id="cat-filter"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => {
            setStartDate("");
            setEndDate("");
            setCategory("");
          }}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
        >
          Reset
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-3 text-base font-semibold text-slate-900">Daily Revenue Trend</h2>
          <SalesTrendChart data={data?.sales_trend ?? []} currency={activeBusiness.currency} />
        </section>
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-3 text-base font-semibold text-slate-900">Revenue by Category</h2>
          <CategoryChart data={data?.category_performance ?? []} />
        </section>
      </div>

      <section className="space-y-2">
        <h2 id="cat-perf-cap" className="text-base font-semibold text-slate-900">
          Product Revenue Breakdown
        </h2>
        <div tabIndex={0} role="region" aria-labelledby="cat-perf-cap" className="sr-table-wrapper">
          <table className="sr-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Category</th>
                <th>Units Sold</th>
                <th>Revenue</th>
              </tr>
            </thead>
            <tbody>
              {(data?.best_sellers ?? []).map((p) => (
                <tr key={p.product_id}>
                  <th>{p.product_name}</th>
                  <td data-label="Category">{p.category}</td>
                  <td data-label="Units Sold">{p.units_sold}</td>
                  <td data-label="Revenue">{formatCurrency(p.revenue, activeBusiness.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
