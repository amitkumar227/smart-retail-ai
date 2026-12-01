"use client";

import React, { useEffect, useState } from "react";
import { API_BASE, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface ReportItem {
  id: string;
  report_type: string;
  format: string;
  created_at: string;
}

export default function ReportsPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [reportType, setReportType] = useState<"sales_summary" | "inventory" | "forecast" | "monthly">("sales_summary");
  const [format, setFormat] = useState<"csv" | "xlsx" | "pdf">("xlsx");
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [busy, setBusy] = useState(false);

  const loadReports = async () => {
    if (!token || !activeBusiness) return;
    const rows = await apiFetch<ReportItem[]>("/reports", {}, { token, businessId: activeBusiness.id });
    setReports(rows);
  };

  useEffect(() => {
    loadReports().catch(() => {});
  }, [token, activeBusiness]);

  const handleGenerate = async () => {
    if (!token || !activeBusiness) return;
    setBusy(true);
    try {
      await apiFetch(
        "/reports/generate",
        {
          method: "POST",
          body: JSON.stringify({ report_type: reportType, format, store_id: activeStoreId }),
        },
        { token, businessId: activeBusiness.id }
      );
      await loadReports();
    } finally {
      setBusy(false);
    }
  };

  const handleDownload = async (report: ReportItem) => {
    if (!token || !activeBusiness) return;
    const res = await fetch(`${API_BASE}/reports/${report.id}/download`, {
      headers: { Authorization: `Bearer ${token}`, "X-Business-Id": activeBusiness.id },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${report.report_type}.${report.format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Business Reports</h1>
        <p className="text-sm text-slate-600">Export sales, inventory, and demand forecast reports in CSV, Excel, or PDF.</p>
      </div>

      <div className="flex flex-wrap items-end gap-4 rounded-xl border border-slate-200 bg-white p-5">
        <div>
          <label htmlFor="rep-type" className="block text-xs font-medium text-slate-700">
            Report type
          </label>
          <select
            id="rep-type"
            value={reportType}
            onChange={(e) => setReportType(e.target.value as typeof reportType)}
            className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="sales_summary">Sales & Product Performance</option>
            <option value="inventory">Inventory & Reorder Status</option>
            <option value="forecast">AI Demand Forecast</option>
            <option value="monthly">Monthly Business Summary</option>
          </select>
        </div>
        <div>
          <label htmlFor="rep-fmt" className="block text-xs font-medium text-slate-700">
            Format
          </label>
          <select
            id="rep-fmt"
            value={format}
            onChange={(e) => setFormat(e.target.value as typeof format)}
            className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="xlsx">Excel (.xlsx)</option>
            <option value="pdf">PDF (.pdf)</option>
            <option value="csv">CSV (.csv)</option>
          </select>
        </div>
        <button
          type="button"
          onClick={handleGenerate}
          disabled={busy}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {busy ? "Generating..." : "Generate Report"}
        </button>
      </div>

      <div tabIndex={0} role="region" aria-label="Generated Reports" className="sr-table-wrapper">
        <table className="sr-table">
          <thead>
            <tr>
              <th>Report</th>
              <th>Format</th>
              <th>Created</th>
              <th>Download</th>
            </tr>
          </thead>
          <tbody>
            {reports.map((r) => (
              <tr key={r.id}>
                <th>{r.report_type.replace("_", " ")}</th>
                <td data-label="Format">{r.format.toUpperCase()}</td>
                <td data-label="Created">{new Date(r.created_at).toLocaleString()}</td>
                <td data-label="Download">
                  <button
                    type="button"
                    onClick={() => handleDownload(r)}
                    className="text-xs font-semibold text-blue-600 hover:underline"
                  >
                    Download
                  </button>
                </td>
              </tr>
            ))}
            {reports.length === 0 && (
              <tr>
                <td colSpan={4} className="text-center text-slate-500">
                  No reports generated yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
