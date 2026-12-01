"use client";

import React, { useEffect, useState } from "react";
import { ForecastChart } from "@/components/Charts";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface ForecastSummary {
  product_id: string;
  product_name: string;
  category: string;
  model_name: string;
  model_version: string;
  confidence_level: string;
  history_days_used: number;
  wmape: number | null;
  mae: number | null;
  total_predicted_p50: number;
  total_predicted_p90: number;
  daily_points: { forecast_date: string; predicted_p50: number; predicted_p90: number }[];
}

export default function ForecastsPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [horizon, setHorizon] = useState(7);
  const [forecasts, setForecasts] = useState<ForecastSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadForecasts = async () => {
    if (!token || !activeBusiness) return;
    const q = activeStoreId ? `?store_id=${activeStoreId}` : "";
    const rows = await apiFetch<ForecastSummary[]>(`/forecasts${q}`, {}, { token, businessId: activeBusiness.id });
    setForecasts(rows);
    if (rows.length > 0 && !selectedId) {
      setSelectedId(rows[0].product_id);
    }
  };

  useEffect(() => {
    loadForecasts().catch(() => {});
  }, [token, activeBusiness, activeStoreId]);

  const handleRunForecast = async () => {
    if (!token || !activeBusiness) return;
    setRunning(true);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ status: string; model_name?: string; confidence_level?: string; forecast_rows?: number }>(
        "/forecasts/generate",
        {
          method: "POST",
          body: JSON.stringify({ store_id: activeStoreId, horizon_days: horizon, run_async: false }),
        },
        { token, businessId: activeBusiness.id }
      );
      setStatusMsg(
        res.status === "no_data"
          ? "No sales history found yet. Upload sales records first."
          : `Forecast refreshed using ${res.model_name} (${res.confidence_level} confidence, ${res.forecast_rows} predictions).`
      );
      await loadForecasts();
    } finally {
      setRunning(false);
    }
  };

  const selected = forecasts.find((f) => f.product_id === selectedId) || forecasts[0] || null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">AI Demand Forecasting</h1>
          <p className="text-sm text-slate-600">
            Tenant-isolated predictions with P50 expected demand and P90 upper safety bounds.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            aria-label="Forecast horizon"
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value={7}>Next 7 days</option>
            <option value={14}>Next 14 days</option>
            <option value={30}>Next 30 days</option>
          </select>
          <button
            type="button"
            onClick={handleRunForecast}
            disabled={running}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {running ? "Training & Forecasting..." : "Generate Forecasts"}
          </button>
        </div>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
          {statusMsg}
        </div>
      )}

      {selected && (
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {selected.product_name} ({selected.category})
              </h2>
              <p className="text-xs text-slate-500">
                Model: {selected.model_name} · Confidence: {selected.confidence_level} · History:{" "}
                {selected.history_days_used} days
                {selected.wmape !== null ? ` · WMAPE: ${(selected.wmape * 100).toFixed(1)}%` : ""}
              </p>
            </div>
            <div className="text-right">
              <p className="text-xs text-slate-500">Total Expected Demand</p>
              <p className="text-xl font-bold text-blue-700">{selected.total_predicted_p50} units</p>
            </div>
          </div>
          <ForecastChart data={selected.daily_points} />
        </section>
      )}

      <div tabIndex={0} role="region" aria-label="Product Forecasts" className="sr-table-wrapper">
        <table className="sr-table">
          <thead>
            <tr>
              <th>Product</th>
              <th>Category</th>
              <th>Model</th>
              <th>Confidence</th>
              <th>Expected (P50)</th>
              <th>Upper Bound (P90)</th>
            </tr>
          </thead>
          <tbody>
            {forecasts.map((f) => (
              <tr
                key={f.product_id}
                onClick={() => setSelectedId(f.product_id)}
                className="cursor-pointer hover:bg-blue-50/50"
              >
                <th>{f.product_name}</th>
                <td data-label="Category">{f.category}</td>
                <td data-label="Model">{f.model_name}</td>
                <td data-label="Confidence">{f.confidence_level}</td>
                <td data-label="Expected (P50)">{f.total_predicted_p50} units</td>
                <td data-label="Upper Bound (P90)">{f.total_predicted_p90} units</td>
              </tr>
            ))}
            {forecasts.length === 0 && (
              <tr>
                <td colSpan={6} className="text-center text-slate-500">
                  Click &ldquo;Generate Forecasts&rdquo; after uploading sales data.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
