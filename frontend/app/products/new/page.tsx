"use client";
import { useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

const TYPES = [
  ["polo", "Polo shirt (knit)"],
  ["tshirt", "T-shirt (knit)"],
  ["shirt", "Basic shirt (woven)"],
  ["trouser", "Trouser (woven)"],
  ["other", "Other garment"],
];

export default function NewProduct() {
  const { user, loading } = useAuth();
  const [f, setF] = useState({ name: "", garment_type: "polo", description: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: any) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const r = await api("/api/products", { method: "POST", body: JSON.stringify(f) });
      window.location.href = `/techpack?id=${r.id}`;
    } catch (e: any) { setErr(String(e.message)); setBusy(false); }
  };

  if (loading) return <div className="max-w-lg mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user) return <div className="max-w-lg mx-auto px-4 py-16 text-sm text-slate-600">Please <Link href="/login" className="text-teal-700 underline">login</Link> to create a product.</div>;

  return (
    <div className="max-w-lg mx-auto py-12 px-4">
      <h1 className="text-2xl font-bold">Create new product</h1>
      <p className="text-sm text-slate-600 mt-1">A new tech pack is started at revision 1 with an empty measurement chart and BOM.</p>
      {err && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2 mt-4 break-words">{err}</p>}
      <form onSubmit={submit} className="space-y-3 bg-white p-6 rounded-lg border shadow-sm mt-4 text-sm">
        <label className="flex flex-col gap-1">Style / product name *
          <input required className="border p-2 rounded" placeholder="e.g. Men's Pique Polo SS26" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Garment type
          <select className="border p-2 rounded" value={f.garment_type} onChange={e => setF({ ...f, garment_type: e.target.value })}>
            {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1">Description / construction notes
          <textarea rows={4} className="border p-2 rounded" placeholder="Fabric, wash, styling notes…" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} />
        </label>
        <button disabled={busy} className="w-full bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white py-2.5 rounded font-medium">{busy ? "Creating…" : "Create & open tech pack"}</button>
      </form>
    </div>
  );
}
