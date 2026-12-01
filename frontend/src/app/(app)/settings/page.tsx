"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

interface Member {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

export default function SettingsPage() {
  const { token, activeBusiness, refreshBusinesses } = useAuth();
  const [members, setMembers] = useState<Member[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("analyst");
  const [branchName, setBranchName] = useState("");
  const [branchLocation, setBranchLocation] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadMembers = async () => {
    if (!token || !activeBusiness) return;
    const rows = await apiFetch<Member[]>("/businesses/current/members", {}, { token, businessId: activeBusiness.id });
    setMembers(rows);
  };

  useEffect(() => {
    loadMembers().catch(() => {});
  }, [token, activeBusiness]);

  const handleAddBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeBusiness) return;
    setErr(null);
    try {
      await apiFetch(
        "/businesses/current/stores",
        { method: "POST", body: JSON.stringify({ name: branchName, location: branchLocation || null }) },
        { token, businessId: activeBusiness.id }
      );
      setBranchName("");
      setBranchLocation("");
      setMsg("Branch added.");
      await refreshBusinesses();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to add branch");
    }
  };

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !activeBusiness) return;
    setErr(null);
    try {
      await apiFetch(
        "/businesses/current/members",
        { method: "POST", body: JSON.stringify({ email: inviteEmail, role: inviteRole }) },
        { token, businessId: activeBusiness.id }
      );
      setInviteEmail("");
      setMsg("Employee permissions updated.");
      await loadMembers();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to add member");
    }
  };

  if (!activeBusiness) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings & Business Profile</h1>
        <p className="text-sm text-slate-600">
          Manage branches and role-based employee permissions for {activeBusiness.name}.
        </p>
      </div>

      {msg && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {msg}
        </div>
      )}
      {err && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {err}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-base font-semibold text-slate-900">Shop Branches ({activeBusiness.stores.length})</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {activeBusiness.stores.map((s) => (
              <li key={s.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2">
                <span className="font-medium text-slate-800">{s.name}</span>
                <span className="text-xs text-slate-500">{s.is_primary ? "Primary" : s.location || "Branch"}</span>
              </li>
            ))}
          </ul>

          <form onSubmit={handleAddBranch} className="mt-4 flex flex-wrap gap-2">
            <input
              type="text"
              required
              placeholder="New branch name"
              value={branchName}
              onChange={(e) => setBranchName(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Location"
              value={branchLocation}
              onChange={(e) => setBranchLocation(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button type="submit" className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white">
              Add Branch
            </button>
          </form>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-base font-semibold text-slate-900">Team Members & Permissions</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {members.map((m) => (
              <li key={m.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2">
                <div>
                  <p className="font-medium text-slate-800">{m.full_name}</p>
                  <p className="text-xs text-slate-500">{m.email}</p>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                  {m.role}
                </span>
              </li>
            ))}
          </ul>

          <form onSubmit={handleInvite} className="mt-4 flex flex-wrap gap-2">
            <input
              type="email"
              required
              placeholder="Employee registered email"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <select
              aria-label="Employee role"
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            >
              <option value="staff">Staff</option>
              <option value="analyst">Analyst</option>
              <option value="manager">Manager</option>
            </select>
            <button type="submit" className="rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white">
              Assign Role
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
