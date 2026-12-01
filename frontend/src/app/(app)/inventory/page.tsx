"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface RecItem {
  product_id: string;
  product_name: string;
  current_stock: number;
  outstanding_po_qty: number;
  avg_daily_demand: number;
  expected_7d_demand: number;
  safety_stock: number;
  reorder_point: number;
  days_of_stock_remaining: number;
  recommended_order_qty: number;
  status: string;
  recommendation: string;
}

export default function InventoryPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [items, setItems] = useState<RecItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadRecommendations = async () => {
    if (!token || !activeBusiness) return;
    const q = activeStoreId ? `?store_id=${activeStoreId}` : "";
    const rows = await apiFetch<RecItem[]>(`/inventory/recommendations${q}`, {}, { token, businessId: activeBusiness.id });
    setItems(rows);
  };

  useEffect(() => {
    loadRecommendations().catch(() => {});
  }, [token, activeBusiness, activeStoreId]);

  const createPurchaseOrder = async (item: RecItem) => {
    if (!token || !activeBusiness) return;
    const qty = Math.max(item.recommended_order_qty, 10);
    await apiFetch(
      "/inventory/purchase-orders",
      {
        method: "POST",
        body: JSON.stringify({
          store_id: activeStoreId,
          product_id: item.product_id,
          quantity_ordered: qty,
        }),
      },
      { token, businessId: activeBusiness.id }
    );
    setStatusMsg(`Created purchase order for ${qty} units of ${item.product_name}.`);
    await loadRecommendations();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Inventory Intelligence</h1>
        <p className="text-sm text-slate-600">
          Reorder Point = (Average Daily Demand × Lead Time) + Safety Stock (P90 − P50).
        </p>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {statusMsg}
        </div>
      )}

      <div tabIndex={0} role="region" aria-label="Inventory Recommendations" className="sr-table-wrapper">
        <table className="sr-table">
          <thead>
            <tr>
              <th>Product</th>
              <th>Stock</th>
              <th>Open PO</th>
              <th>7d Demand</th>
              <th>Reorder Point</th>
              <th>Days Left</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.product_id}>
                <th>{item.product_name}</th>
                <td data-label="Stock">{item.current_stock}</td>
                <td data-label="Open PO">{item.outstanding_po_qty}</td>
                <td data-label="7d Demand">{item.expected_7d_demand}</td>
                <td data-label="Reorder Point">{item.reorder_point}</td>
                <td data-label="Days Left">{item.days_of_stock_remaining >= 999 ? "90+" : `${item.days_of_stock_remaining}d`}</td>
                <td data-label="Status">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      item.status === "out_of_stock"
                        ? "bg-red-100 text-red-800"
                        : item.status === "reorder_soon"
                        ? "bg-amber-100 text-amber-800"
                        : item.status === "overstock" || item.status === "slow_mover"
                        ? "bg-slate-100 text-slate-700"
                        : "bg-emerald-100 text-emerald-800"
                    }`}
                  >
                    {item.status.replace("_", " ")}
                  </span>
                </td>
                <td data-label="Action">
                  {item.recommended_order_qty > 0 ? (
                    <button
                      type="button"
                      onClick={() => createPurchaseOrder(item)}
                      className="text-xs font-semibold text-blue-600 hover:underline"
                    >
                      Order {item.recommended_order_qty}
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">—</span>
                  )}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={8} className="text-center text-slate-500">
                  Set initial stock in Products or upload a file with a Current Stock column.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
