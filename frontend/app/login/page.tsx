"use client";
import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const { setUser } = useAuth();

  const submit = async (e: any) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const r = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      localStorage.setItem("token", r.access_token);
      setUser(r.user);
      window.location.href = "/dashboard";
    } catch (e: any) {
      setErr("Invalid email or password.");
    } finally { setBusy(false); }
  };

  return (
    <div className="max-w-md mx-auto py-16 px-4">
      <h1 className="text-2xl font-bold">Login</h1>
      <p className="text-sm text-slate-600 mt-1">Welcome back to AI Merchandiser BD.</p>
      {err && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2 mt-4">{err}</p>}
      <form onSubmit={submit} className="space-y-3 bg-white p-6 rounded-lg border shadow-sm mt-4">
        <label className="text-sm flex flex-col gap-1">Email
          <input type="email" required autoComplete="email" className="border p-2 rounded" value={email} onChange={e => setEmail(e.target.value)} />
        </label>
        <label className="text-sm flex flex-col gap-1">Password
          <input type="password" required autoComplete="current-password" className="border p-2 rounded" value={password} onChange={e => setPassword(e.target.value)} />
        </label>
        <button disabled={busy} className="w-full bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white py-2.5 rounded font-medium">{busy ? "Signing in…" : "Login"}</button>
      </form>
      <p className="text-sm text-slate-600 mt-4">New here? <Link href="/register" className="text-teal-700 underline">Create an account</Link></p>
    </div>
  );
}
