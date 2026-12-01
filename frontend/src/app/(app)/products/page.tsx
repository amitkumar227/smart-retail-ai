"use client";

import React, { useEffect, useState } from "react";
import { apiFetch, formatCurrency } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface ProductRow {
  id: string;
  name: string;
  category_name: string;
  sku: string | null;
  unit_price: number;
  cost_price: number | null;
  lead_time_days: number;
  safety_stock: number;
  current_stock: number | null;
}

export default function ProductsPage() {
  const { token, activeBusiness, activeStoreId } = useAuth();
  const [products, setProducts] = useState<ProductRow[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [stockVal, setStockVal] = useState("");
  const [leadTimeVal, setLeadTimeVal] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  const loadProducts = async () => {
    if (!token || !activeBusiness) return;
    const q = activeStoreId ? `?store_id=${activeStoreId}` : "";
    const rows = await apiFetch<ProductRow[]>(`/products${q}`, {}, { token, businessId: activeBusiness.id });
    setProducts(rows);
  };

  useEffect(() => {
    loadProducts().catch(() => {});
  }, [token, activeBusiness, activeStoreId]);

  const handleSaveStock = async (prod: ProductRow) => {
    if (!token || !activeBusiness) return;
    await apiFetch(
      `/products/${prod.id}/stock`,
      {
        method: "PATCH",
        body: JSON.stringify({
          store_id: activeStoreId,
          current_stock: Number(stockVal || 0),
          lead_time_days: leadTimeVal ? Number(leadTimeVal) : undefined,
        }),
      },
      { token, businessId: activeBusiness.id }
    );
    setEditingId(null);
    setMessage(`Updated stock for ${prod.name}.`);
    await loadProducts();
  };

  if (!activeBusiness) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Products & Categories</h1>
        <p className="text-sm text-slate-600">Manage your SKU catalogue, selling prices, lead times, and stock counts.</p>
      </div>

      {message && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      <div tabIndex={0} role="region" aria-label="Product Catalogue" className="sr-table-wrapper">
        <table className="sr-table">
          <thead>
            <tr>
              <th>Product</th>
              <th>Category</th>
              <th>Selling Price</th>
              <th>Cost Price</th>
              <th>Lead Time</th>
              <th>Current Stock</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {products.map((p) => (
              <tr key={p.id}>
                <th>{p.name}</th>
                <td data-label="Category">{p.category_name}</td>
                <td data-label="Selling Price">{formatCurrency(p.unit_price, activeBusiness.currency)}</td>
                <td data-label="Cost Price">
                  {p.cost_price !== null ? formatCurrency(p.cost_price, activeBusiness.currency) : "—"}
                </td>
                <td data-label="Lead Time">
                  {editingId === p.id ? (
                    <input
                      type="number"
                      min={1}
                      value={leadTimeVal}
                      onChange={(e) => setLeadTimeVal(e.target.value)}
                      className="w-20 rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                  ) : (
                    `${p.lead_time_days}d`
                  )}
                </td>
                <td data-label="Current Stock">
                  {editingId === p.id ? (
                    <input
                      type="number"
                      min={0}
                      value={stockVal}
                      onChange={(e) => setStockVal(e.target.value)}
                      className="w-24 rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                  ) : (
                    p.current_stock ?? "Not set"
                  )}
                </td>
                <td data-label="Action">
                  {editingId === p.id ? (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleSaveStock(p)}
                        className="text-xs font-semibold text-blue-600 hover:underline"
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="text-xs text-slate-500 hover:underline"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(p.id);
                        setStockVal(String(p.current_stock ?? 0));
                        setLeadTimeVal(String(p.lead_time_days));
                      }}
                      className="text-xs font-medium text-blue-600 hover:underline"
                    >
                      Edit stock
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {products.length === 0 && (
              <tr>
                <td colSpan={7} className="text-center text-slate-500">
                  No products found. Upload a dataset first.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
