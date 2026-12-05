"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

const STATUSES = ["new", "read", "resolved"] as const;
const BADGE: Record<string, string> = {
  new: "bg-amber-100 text-amber-900 border-amber-200",
  read: "bg-slate-100 text-slate-700 border-slate-200",
  resolved: "bg-teal-50 text-teal-800 border-teal-200",
};

export default function AdminFeedback() {
  const { user, loading } = useAuth();
  const [summary, setSummary] = useState<any>(null);
  const [items, setItems] = useState<any[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [err, setErr] = useState("");

  const load = async (status = filter) => {
    try {
      setSummary(await api("/api/admin/feedback/summary"));
      setItems(await api(`/api/admin/feedback${status ? `?status=${status}` : ""}`));
    } catch (e: any) { setErr(String(e.message)); }
  };

  useEffect(() => { if (user?.role === "super_admin") load(); }, [user]);

  const setStatus = async (id: number, status: string) => {
    await api(`/api/admin/feedback/${id}/status`, { method: "PUT", body: JSON.stringify({ status }) });
    load();
  };

  const applyFilter = async (s: string) => { setFilter(s); await load(s); };

  if (loading) return <div className="max-w-5xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user || user.role !== "super_admin") return (
    <div className="max-w-xl mx-auto px-4 py-16 text-sm text-slate-600">
      Feedback inbox is restricted to super administrators. <Link href="/dashboard" className="text-teal-700 underline">Back to dashboard</Link>
    </div>
  );

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Feedback inbox</h1>
          <p className="text-sm text-slate-600">Messages sent through the in-app feedback button.</p>
        </div>
        <Link href="/admin" className="text-sm text-teal-700 underline">Back to admin</Link>
      </div>

      {err && <p className="text-sm text-red-600 mt-3">{err}</p>}

      {summary && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-5">
          {[
            ["Total", summary.total],
            ["Unread", summary.unread],
            ["Average rating", summary.average_rating ?? "—"],
            ["Resolved", summary.by_status?.resolved ?? 0],
          ].map(([l, v]: any) => (
            <div key={l} className="card p-4">
              <div className="text-xs uppercase tracking-wide text-slate-500">{l}</div>
              <div className="text-2xl font-semibold mt-1">{String(v)}</div>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-2 mt-6 text-sm">
        {["", ...STATUSES].map(s => (
          <button
            key={s || "all"}
            onClick={() => applyFilter(s)}
            className={`px-3 py-1.5 rounded-full border ${filter === s ? "bg-teal-700 border-teal-700 text-white" : "bg-white border-slate-300 text-slate-600 hover:border-teal-500"}`}
          >
            {s || "All"}
          </button>
        ))}
      </div>

      <div className="mt-4 space-y-3">
        {items.length === 0 && <div className="card p-8 text-center text-sm text-slate-500">No feedback yet.</div>}
        {items.map(f => (
          <article key={f.id} className="card p-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`text-xs px-2 py-0.5 rounded-full border capitalize ${BADGE[f.status] || BADGE.read}`}>{f.status}</span>
              <span className="text-xs px-2 py-0.5 rounded bg-slate-100 capitalize">{f.category}</span>
              {f.rating ? <span className="text-amber-500 text-xs">{"★".repeat(f.rating)}</span> : null}
              <span className="text-xs text-slate-400 ml-auto">{f.created_at}</span>
            </div>
            <p className="mt-2 whitespace-pre-wrap break-words">{f.message}</p>
            <div className="mt-2 text-xs text-slate-500 flex flex-wrap gap-x-4 gap-y-1">
              {f.name && <span>{f.name}</span>}
              {f.contact && <a href={`mailto:${f.contact}`} className="text-teal-700 underline">{f.contact}</a>}
              {f.page && <span>page: {f.page}</span>}
              {f.user_id ? <span>signed in (#{f.user_id})</span> : <span>anonymous</span>}
            </div>
            <div className="mt-3 flex gap-2">
              {STATUSES.filter(s => s !== f.status).map(s => (
                <button key={s} onClick={() => setStatus(f.id, s)} className="px-2.5 py-1 border rounded text-xs capitalize hover:bg-slate-50">
                  Mark {s}
                </button>
              ))}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
