"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";

export default function HomePage() {
  const { user, businesses, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (user) {
      router.replace(businesses.length > 0 ? "/dashboard" : "/onboarding");
    }
  }, [loading, user, businesses, router]);

  return (
    <div className="min-h-dvh bg-gradient-to-b from-slate-900 via-slate-900 to-blue-950 text-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <span className="text-xl font-bold tracking-tight">SmartRetail AI</span>
        <div className="flex items-center gap-3">
          <Link href="/login" className="rounded-lg px-4 py-2 text-sm font-medium text-slate-200 hover:text-white">
            Sign in
          </Link>
          <Link
            href="/register"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Create account
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-20 text-center">
        <p className="inline-block rounded-full border border-blue-400/30 bg-blue-500/10 px-4 py-1 text-xs font-medium text-blue-200">
          Multi-tenant Retail Intelligence SaaS
        </p>
        <h1 className="mt-6 text-4xl font-extrabold tracking-tight sm:text-6xl">
          Your business data. Your insights. Smarter decisions.
        </h1>
        <p className="mx-auto mt-6 max-w-2xl text-lg text-slate-300">
          A personal data analyst for every shopkeeper—grocery marts, clothing stores, electronics shops, and
          pharmacies. Upload CSV or Excel files, isolate tenant data with PostgreSQL Row-Level Security, and get AI
          demand forecasts and reorder alerts.
        </p>
        <div className="mt-10 flex flex-wrap justify-center gap-4">
          <Link
            href="/register"
            className="rounded-xl bg-blue-600 px-6 py-3 text-base font-semibold text-white shadow-lg hover:bg-blue-500"
          >
            Start your shop workspace
          </Link>
          <Link
            href="/login"
            className="rounded-xl border border-slate-600 px-6 py-3 text-base font-semibold text-slate-100 hover:bg-slate-800"
          >
            Sign in to existing shop
          </Link>
        </div>

        <section className="mt-20 grid gap-6 text-left sm:grid-cols-3">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <h2 className="text-base font-semibold text-white">Smart Upload Wizard</h2>
            <p className="mt-2 text-sm text-slate-400">
              Auto-detects columns, flags sensitive PII fields, validates dates and currencies, and deduplicates repeat
              imports.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <h2 className="text-base font-semibold text-white">Tenant-Isolated ML Forecasting</h2>
            <p className="mt-2 text-sm text-slate-400">
              Routes between moving average, seasonal naive, and LightGBM quantile P50/P90 models based on your shop&apos;s
              history.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <h2 className="text-base font-semibold text-white">Inventory Intelligence</h2>
            <p className="mt-2 text-sm text-slate-400">
              Turns demand predictions into Reorder Points, Days Remaining, slow-mover flags, and exportable PDF/Excel
              reports.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}
