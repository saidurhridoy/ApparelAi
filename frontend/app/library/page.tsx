"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function Library() {
  const { user, loading } = useAuth();
  const [products, setProducts] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");

  const load = () => api("/api/products").then(setProducts).catch((e: any) => setErr(String(e.message)));
  useEffect(() => { if (user) load(); }, [user]);

  const dup = async (id: number) => { await api(`/api/products/${id}/duplicate`, { method: "POST" }); load(); };
  const del = async (id: number, name: string) => {
    if (!confirm(`Delete "${name}" and its measurements, BOM and documents? This cannot be undone.`)) return;
    await api(`/api/products/${id}`, { method: "DELETE" }); load();
  };

  if (loading) return <div className="max-w-7xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user) return <div className="max-w-xl mx-auto px-4 py-16 text-sm text-slate-600">Please <Link href="/login" className="text-teal-700 underline">login</Link> to view your library.</div>;

  const filtered = products.filter(p => `${p.name} ${p.garment_type} ${p.status}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Product Library</h1>
          <p className="text-sm text-slate-600">{products.length} saved product{products.length === 1 ? "" : "s"} with tech packs and revisions.</p>
        </div>
        <div className="flex gap-2">
          <input className="border p-2 rounded text-sm" placeholder="Search products…" value={q} onChange={e => setQ(e.target.value)} />
          <Link href="/products/new" className="px-4 py-2 bg-teal-700 text-white rounded text-sm whitespace-nowrap">+ New</Link>
        </div>
      </div>
      {err && <p className="text-sm text-red-600 mt-3">{err}</p>}
      {filtered.length === 0 ? (
        <div className="bg-white border rounded-lg p-8 mt-6 text-center text-sm text-slate-500">
          No products found. <Link href="/products/new" className="text-teal-700 underline">Create your first product</Link>.
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-6">
          {filtered.map(p => (
            <div key={p.id} className="bg-white border rounded-lg p-4 shadow-sm flex flex-col">
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-semibold truncate">{p.name}</h3>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-100 capitalize whitespace-nowrap">{p.status}</span>
              </div>
              <p className="text-xs text-slate-500 capitalize mt-1">{p.garment_type} · Revision {p.revision}</p>
              {p.description && <p className="text-xs text-slate-600 mt-2 line-clamp-2">{p.description}</p>}
              <div className="flex gap-3 mt-auto pt-3 text-sm">
                <Link href={`/techpack?id=${p.id}`} className="text-teal-700 underline">Open tech pack</Link>
                <Link href={`/products/${p.id}`} className="text-slate-700 underline">Edit spec</Link>
                <button onClick={() => dup(p.id)} className="text-slate-700 underline">Duplicate</button>
                <button onClick={() => del(p.id, p.name)} className="text-red-600 underline ml-auto">Delete</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
