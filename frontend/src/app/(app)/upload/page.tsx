"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const STANDARD_FIELDS = [
  { value: "ignore", label: "Ignore column" },
  { value: "sale_date", label: "Date (sale_date)" },
  { value: "product_name", label: "Product Name" },
  { value: "sku", label: "SKU / Barcode" },
  { value: "category", label: "Category" },
  { value: "quantity", label: "Quantity Sold" },
  { value: "unit_price", label: "Selling Price" },
  { value: "cost_price", label: "Cost / Purchase Price" },
  { value: "discount", label: "Discount Amount" },
  { value: "order_id", label: "Order / Bill ID" },
  { value: "current_stock", label: "Current Stock" },
  { value: "lead_time_days", label: "Supplier Lead Time (days)" },
];

interface PreviewState {
  upload_id: string;
  filename: string;
  columns: string[];
  suggested_mapping: Record<string, string>;
  pii_columns_flagged: string[];
  suggested_granularity: "transaction" | "daily_summary" | "inventory_snapshot";
  row_count: number;
  preview_rows: Record<string, string>[];
}

interface ValidationState {
  is_valid: boolean;
  has_partial_valid: boolean;
  errors: { row: number; field: string; message: string }[];
  warnings: string[];
  blocked_pii_columns: string[];
  valid_row_count: number;
  duplicate_in_file_count: number;
  has_cost_price: boolean;
}

interface UploadRecord {
  id: string;
  filename: string;
  granularity: string;
  status: string;
  row_count: number;
  inserted_rows: number;
  duplicate_rows: number;
  created_at: string;
}

export default function UploadPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [columnMap, setColumnMap] = useState<Record<string, string>>({});
  const [granularity, setGranularity] = useState<"transaction" | "daily_summary" | "inventory_snapshot">("daily_summary");
  const [dateFormat, setDateFormat] = useState("auto");
  const [replaceOverlapping, setReplaceOverlapping] = useState(false);
  const [templateName, setTemplateName] = useState("");
  const [validation, setValidation] = useState<ValidationState | null>(null);
  const [history, setHistory] = useState<UploadRecord[]>([]);
  const [rollbackTarget, setRollbackTarget] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = async () => {
    if (!token || !activeBusiness) return;
    const rows = await apiFetch<UploadRecord[]>("/uploads", {}, { token, businessId: activeBusiness.id });
    setHistory(rows);
  };

  useEffect(() => {
    loadHistory().catch(() => {});
  }, [token, activeBusiness]);

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !token || !activeBusiness) return;
    setError(null);
    setMessage(null);
    setValidation(null);
    setBusy(true);

    try {
      const form = new FormData();
      form.append("file", file);
      const q = activeStoreId ? `?store_id=${activeStoreId}` : "";
      const res = await apiFetch<PreviewState>(
        `/uploads/preview${q}`,
        { method: "POST", body: form },
        { token, businessId: activeBusiness.id }
      );
      setPreview(res);
      setColumnMap(res.suggested_mapping);
      setGranularity(res.suggested_granularity);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload file");
    } finally {
      setBusy(false);
    }
  };

  const handleValidate = async () => {
    if (!preview || !token || !activeBusiness) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<ValidationState>(
        `/uploads/${preview.upload_id}/validate`,
        {
          method: "POST",
          body: JSON.stringify({
            column_map: columnMap,
            granularity,
            date_format: dateFormat,
            replace_overlapping_dates: replaceOverlapping,
          }),
        },
        { token, businessId: activeBusiness.id }
      );
      setValidation(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCommit = async () => {
    if (!preview || !token || !activeBusiness) return;
    setBusy(true);
    setError(null);
    try {
      const rec = await apiFetch<UploadRecord>(
        `/uploads/${preview.upload_id}/commit`,
        {
          method: "POST",
          body: JSON.stringify({
            column_map: columnMap,
            granularity,
            date_format: dateFormat,
            replace_overlapping_dates: replaceOverlapping,
            save_template_name: templateName || null,
          }),
        },
        { token, businessId: activeBusiness.id }
      );
      setMessage(`Imported ${rec.inserted_rows} rows (${rec.duplicate_rows} duplicates skipped).`);
      setPreview(null);
      setValidation(null);
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import commit failed");
    } finally {
      setBusy(false);
    }
  };

  const confirmRollback = async () => {
    if (!rollbackTarget || !token || !activeBusiness) return;
    try {
      await apiFetch(
        `/uploads/${rollbackTarget}/rollback`,
        { method: "POST" },
        { token, businessId: activeBusiness.id }
      );
      setMessage("Upload rolled back and associated records removed.");
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rollback failed");
    } finally {
      setRollbackTarget(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Smart Data Upload Wizard</h1>
        <p className="text-sm text-slate-600">
          Upload CSV or Excel (.xlsx) sales or stock files. Columns are auto-detected and sensitive PII columns are
          automatically blocked.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      {/* Step 1: Select File */}
      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="text-base font-semibold text-slate-900">1. Upload CSV or Excel file</h2>
        <p className="mt-1 text-xs text-slate-500">Maximum size 25 MB. Supports .csv and .xlsx formats.</p>
        <label className="mt-4 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center hover:border-blue-500 hover:bg-blue-50/40">
          <span className="text-sm font-semibold text-slate-800">
            {busy ? "Processing file..." : "Choose a CSV or Excel file to stage"}
          </span>
          <span className="mt-1 text-xs text-slate-500">Date, Product, Quantity, Price, Stock, Order ID</span>
          <input type="file" accept=".csv,.xlsx" onChange={handleFileSelect} className="sr-only" disabled={busy} />
        </label>
      </section>

      {/* Step 2: Column Mapping & Validation */}
      {preview && (
        <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                2. Map Columns — {preview.filename} ({preview.row_count} rows)
              </h2>
              {preview.pii_columns_flagged.length > 0 && (
                <p className="mt-1 text-xs font-medium text-amber-700">
                  Privacy safeguard: Blocked PII columns ({preview.pii_columns_flagged.join(", ")}).
                </p>
              )}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="granularity-select" className="block text-xs font-medium text-slate-700">
                File granularity
              </label>
              <select
                id="granularity-select"
                value={granularity}
                onChange={(e) => setGranularity(e.target.value as typeof granularity)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="daily_summary">Daily Product Summary</option>
                <option value="transaction">Order / Bill Transactions</option>
                <option value="inventory_snapshot">Inventory Stock Snapshot</option>
              </select>
            </div>

            <div>
              <label htmlFor="date-format-select" className="block text-xs font-medium text-slate-700">
                Date format
              </label>
              <select
                id="date-format-select"
                value={dateFormat}
                onChange={(e) => setDateFormat(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="auto">Auto-detect</option>
                <option value="DD-MM-YY">DD-MM-YY (e.g. 01-11-26)</option>
                <option value="YYYY-MM-DD">YYYY-MM-DD (ISO)</option>
                <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                <option value="MM/DD/YYYY">MM/DD/YYYY</option>
              </select>
            </div>

            <div className="flex items-end">
              <label className="flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={replaceOverlapping}
                  onChange={(e) => setReplaceOverlapping(e.target.checked)}
                />
                Replace existing daily summaries for overlapping dates
              </label>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {preview.columns.map((col) => {
              const isPii = preview.pii_columns_flagged.includes(col);
              return (
                <div key={col} className="rounded-lg border border-slate-200 p-3">
                  <p className="truncate text-xs font-semibold text-slate-800">{col}</p>
                  {isPii ? (
                    <p className="mt-1 text-xs text-amber-700">Blocked (PII Safeguard)</p>
                  ) : (
                    <select
                      aria-label={`Map column ${col}`}
                      value={columnMap[col] || "ignore"}
                      onChange={(e) => setColumnMap((prev) => ({ ...prev, [col]: e.target.value }))}
                      className="mt-1.5 w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs"
                    >
                      {STANDARD_FIELDS.map((f) => (
                        <option key={f.value} value={f.value}>
                          {f.label}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              );
            })}
          </div>

          <div>
            <h3 id="preview-rows-cap" className="mb-2 text-sm font-semibold text-slate-800">
              Preview (first {preview.preview_rows.length} rows)
            </h3>
            <div tabIndex={0} role="region" aria-labelledby="preview-rows-cap" className="sr-table-wrapper">
              <table className="sr-table">
                <thead>
                  <tr>
                    {preview.columns.map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.preview_rows.slice(0, 8).map((row, idx) => (
                    <tr key={idx}>
                      {preview.columns.map((c) => (
                        <td key={c} data-label={c}>
                          {row[c]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {validation && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
              <p className="font-semibold text-slate-900">
                Validation Summary: {validation.valid_row_count} valid rows, {validation.errors.length} row errors,{" "}
                {validation.duplicate_in_file_count} in-file duplicates
              </p>
              {validation.warnings.map((w, i) => (
                <p key={i} className="mt-1 text-xs text-amber-800">
                  Warning: {w}
                </p>
              ))}
              {validation.errors.slice(0, 5).map((err, i) => (
                <p key={i} className="mt-1 text-xs text-red-700">
                  Row {err.row} ({err.field}): {err.message}
                </p>
              ))}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              type="text"
              placeholder="Optional: save mapping template name"
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs sm:w-72"
            />
            <div className="flex gap-3">
              <button
                type="button"
                onClick={handleValidate}
                disabled={busy}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Validate Dataset
              </button>
              <button
                type="button"
                onClick={handleCommit}
                disabled={busy}
                className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {busy ? "Importing..." : "Confirm & Import"}
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Upload History */}
      <section className="space-y-3">
        <h2 id="upload-history-cap" className="text-base font-semibold text-slate-900">
          Import History
        </h2>
        <div tabIndex={0} role="region" aria-labelledby="upload-history-cap" className="sr-table-wrapper">
          <table className="sr-table">
            <thead>
              <tr>
                <th>Filename</th>
                <th>Granularity</th>
                <th>Status</th>
                <th>Inserted</th>
                <th>Duplicates</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {history.map((u) => (
                <tr key={u.id}>
                  <th>{u.filename}</th>
                  <td data-label="Granularity">{u.granularity}</td>
                  <td data-label="Status">{u.status}</td>
                  <td data-label="Inserted">{u.inserted_rows}</td>
                  <td data-label="Duplicates">{u.duplicate_rows}</td>
                  <td data-label="Action">
                    {u.status === "completed" && (
                      <button
                        type="button"
                        onClick={() => setRollbackTarget(u.id)}
                        className="text-xs font-medium text-red-600 hover:underline"
                      >
                        Rollback
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {history.length === 0 && (
                <tr>
                  <td colSpan={6} className="text-center text-slate-500">
                    No uploads yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <ConfirmDialog
        open={rollbackTarget !== null}
        title="Roll back this import?"
        description="All sales and stock deductions created by this upload will be permanently deleted for this shop."
        confirmLabel="Rollback import"
        destructive
        onConfirm={confirmRollback}
        onCancel={() => setRollbackTarget(null)}
      />
    </div>
  );
}
