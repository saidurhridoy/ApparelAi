"use client";
import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

const ROLES = [
  ["individual", "Individual professional"],
  ["factory_admin", "Factory admin"],
  ["merchandiser", "Merchandiser"],
  ["designer", "Designer"],
  ["team_member", "Team member"],
];

export default function Register() {
  const [f, setF] = useState({ email: "", password: "", full_name: "", role: "individual", organization_name: "", organization_type: "factory" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const submit = async (e: any) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      await api("/api/auth/register", { method: "POST", body: JSON.stringify(f) });
      setDone(true);
      setTimeout(() => { window.location.href = "/login"; }, 1200);
    } catch (e: any) {
      let msg = "Registration failed.";
      try { msg = JSON.parse(String(e.message)).detail || msg; } catch { msg = String(e.message).slice(0, 200) || msg; }
      setErr(msg);
    } finally { setBusy(false); }
  };

  return (
    <div className="max-w-md mx-auto py-16 px-4">
      <h1 className="text-2xl font-bold">Create your account</h1>
      <p className="text-sm text-slate-600 mt-1">Free plan included. Factory and buying-house teams get a separate workspace.</p>
      {err && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2 mt-4 break-words">{err}</p>}
      {done && <p className="text-sm text-teal-800 bg-teal-50 border border-teal-200 rounded p-2 mt-4">Account created. Redirecting to login…</p>}
      <form onSubmit={submit} className="space-y-3 bg-white p-6 rounded-lg border shadow-sm mt-4 text-sm">
        <label className="flex flex-col gap-1">Full name
          <input className="border p-2 rounded" value={f.full_name} onChange={e => setF({ ...f, full_name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Email
          <input type="email" required autoComplete="email" className="border p-2 rounded" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Password (min 8 characters)
          <input type="password" required minLength={8} autoComplete="new-password" className="border p-2 rounded" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Your role
          <select className="border p-2 rounded" value={f.role} onChange={e => setF({ ...f, role: e.target.value })}>
            {ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1">Organization name <span className="text-xs text-slate-500">(optional — creates a new workspace)</span>
          <input className="border p-2 rounded" placeholder="e.g. Dhaka Apparels Ltd." value={f.organization_name} onChange={e => setF({ ...f, organization_name: e.target.value })} />
        </label>
        {f.organization_name && (
          <label className="flex flex-col gap-1">Organization type
            <select className="border p-2 rounded" value={f.organization_type} onChange={e => setF({ ...f, organization_type: e.target.value })}>
              <option value="factory">Garment factory</option>
              <option value="buying_house">Buying house</option>
            </select>
          </label>
        )}
        <button disabled={busy} className="w-full bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white py-2.5 rounded font-medium">{busy ? "Creating…" : "Create account"}</button>
      </form>
      <p className="text-sm text-slate-600 mt-4">Already registered? <Link href="/login" className="text-teal-700 underline">Login</Link></p>
    </div>
  );
}
