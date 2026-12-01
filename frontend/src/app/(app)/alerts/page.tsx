"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface AlertItem {
  id: string;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  is_resolved: boolean;
  created_at: string;
}

export default function AlertsPage() {
  const { token, activeBusiness } = useAuth();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);

  const loadAlerts = async () => {
    if (!token || !activeBusiness) return;
    const rows = await apiFetch<AlertItem[]>("/inventory/alerts", {}, { token, businessId: activeBusiness.id });
    setAlerts(rows);
  };

  useEffect(() => {
    loadAlerts().catch(() => {});
  }, [token, activeBusiness]);

  const handleResolve = async (id: string) => {
    if (!token || !activeBusiness) return;
    await apiFetch(`/inventory/alerts/${id}/resolve`, { method: "POST" }, { token, businessId: activeBusiness.id });
    await loadAlerts();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Alerts & Recommendations</h1>
        <p className="text-sm text-slate-600">Actionable low-stock, reorder, overstock, and slow-mover notifications.</p>
      </div>

      <div className="space-y-3">
        {alerts.map((a) => (
          <div
            key={a.id}
            className={`flex flex-wrap items-center justify-between gap-4 rounded-xl border p-4 ${
              a.severity === "critical"
                ? "border-red-200 bg-red-50"
                : a.severity === "warning"
                ? "border-amber-200 bg-amber-50"
                : "border-slate-200 bg-white"
            }`}
          >
            <div>
              <p className="text-sm font-semibold text-slate-900">{a.title}</p>
              <p className="mt-1 text-xs text-slate-700">{a.message}</p>
            </div>
            <button
              type="button"
              onClick={() => handleResolve(a.id)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Mark resolved
            </button>
          </div>
        ))}
        {alerts.length === 0 && (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
            No active alerts. Run &ldquo;Generate Forecasts&rdquo; to evaluate stock against predicted demand.
          </div>
        )}
      </div>
    </div>
  );
}
