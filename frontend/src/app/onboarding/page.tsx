"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Business, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function OnboardingPage() {
  const router = useRouter();
  const { token, refreshBusinesses, setActiveBusinessId } = useAuth();
  const [name, setName] = useState("");
  const [category, setCategory] = useState<"grocery" | "clothing" | "electronics" | "pharmacy" | "other">("grocery");
  const [currency, setCurrency] = useState("INR");
  const [address, setAddress] = useState("");
  const [primaryStoreName, setPrimaryStoreName] = useState("Main Branch");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    setSubmitting(true);
    try {
      const created = await apiFetch<Business>(
        "/businesses",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            category,
            currency,
            address: address || null,
            primary_store_name: primaryStoreName,
          }),
        },
        { token }
      );
      await refreshBusinesses();
      setActiveBusinessId(created.id);
      router.push("/upload");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create shop profile");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex min-h-dvh items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-bold text-slate-900">Set up your shop profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Your shop gets its own isolated database partition, analytics, and forecasting models.
        </p>

        {error && (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div className="sr-field">
            <label htmlFor="shop-name" className="block text-sm font-medium text-slate-800">
              Shop / Business name
            </label>
            <input
              id="shop-name"
              type="text"
              required
              minLength={2}
              placeholder="e.g. Sunrise Grocery Mart"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="shop-category" className="block text-sm font-medium text-slate-800">
                Retail category
              </label>
              <select
                id="shop-category"
                value={category}
                onChange={(e) => setCategory(e.target.value as typeof category)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="grocery">Grocery Mart</option>
                <option value="clothing">Clothing / Fashion Store</option>
                <option value="electronics">Electronics / Tech Store</option>
                <option value="pharmacy">Pharmacy (PII-guarded)</option>
                <option value="other">Other Retail</option>
              </select>
            </div>

            <div>
              <label htmlFor="shop-currency" className="block text-sm font-medium text-slate-800">
                Currency
              </label>
              <select
                id="shop-currency"
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="EUR">EUR (€)</option>
                <option value="GBP">GBP (£)</option>
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="branch-name" className="block text-sm font-medium text-slate-800">
              Primary branch name
            </label>
            <input
              id="branch-name"
              type="text"
              required
              value={primaryStoreName}
              onChange={(e) => setPrimaryStoreName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="shop-address" className="block text-sm font-medium text-slate-800">
              Address (optional)
            </label>
            <input
              id="shop-address"
              type="text"
              autoComplete="street-address"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {submitting ? "Creating shop workspace..." : "Create shop & upload data"}
          </button>
        </form>
      </div>
    </main>
  );
}
