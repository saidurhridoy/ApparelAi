"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

export default function ProductDetail() {
  const params = useParams();
  const pid = String(params?.id || "");
  const [p, setP] = useState<any>(null);
  const [f, setF] = useState({ name: "", garment_type: "", description: "", status: "draft" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!pid) return;
    api(`/api/products/${pid}`).then((r: any) => {
      setP(r);
      setF({ name: r.name, garment_type: r.garment_type || "", description: r.description || "", status: r.status });
    }).catch((e: any) => setMsg({ ok: false, text: String(e.message) }));
  }, [pid]);

  const save = async (e: any) => {
    e.preventDefault(); setBusy(true);
    try {
      const r = await api(`/api/products/${pid}`, { method: "PUT", body: JSON.stringify(f) });
      setP(r); setMsg({ ok: true, text: "Specification saved." });
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  if (!p) return <div className="max-w-3xl mx-auto px-4 py-16 text-sm text-slate-500">{msg?.text || "Loading…"}</div>;

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{p.name}</h1>
          <p className="text-sm text-slate-600 capitalize">{p.garment_type} · Revision {p.revision} · {p.status}</p>
        </div>
        <Link href={`/techpack?id=${p.id}`} className="px-3 py-1.5 bg-teal-700 text-white rounded text-sm">Open tech pack</Link>
      </div>
      {msg && <div className={`mt-4 text-sm rounded p-3 border ${msg.ok ? "bg-teal-50 border-teal-200" : "bg-red-50 border-red-200 text-red-800"}`}>{msg.text}</div>}
      <form onSubmit={save} className="bg-white border rounded-lg p-5 mt-5 text-sm grid gap-3">
        <label className="flex flex-col gap-1">Style name
          <input required className="input" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Garment type
          <select className="input" value={f.garment_type} onChange={e => setF({ ...f, garment_type: e.target.value })}>
            {["polo", "tshirt", "shirt", "trouser", "other"].map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1">Status
          <select className="input" value={f.status} onChange={e => setF({ ...f, status: e.target.value })}>
            <option value="draft">Draft</option><option value="review">In review</option><option value="approved">Approved</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">Construction notes
          <textarea rows={5} className="input" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} />
        </label>
        <button disabled={busy} className="btn-primary">{busy ? "Saving…" : "Save specification"}</button>
      </form>
      {p.ai_analysis && (
        <div className="bg-white border rounded-lg p-5 mt-4 text-sm">
          <h2 className="font-semibold">Stored design analysis</h2>
          <p className="text-xs text-slate-500 mt-1">Mode: {p.ai_analysis.mode} · human reviewed: {p.ai_analysis.reviewed_by_user ? "yes" : "no"}</p>
          {p.ai_analysis.reference_image && (
            <div className="mt-3 flex items-start gap-3">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={p.ai_analysis.reference_image} alt="Uploaded design reference" className="w-28 h-28 object-contain border rounded bg-slate-50" />
              <p className="text-xs text-slate-500 max-w-xs">This photo goes on the tech pack cover. It is stored as a downscaled JPEG, not the original upload.</p>
            </div>
          )}
          <pre className="text-xs bg-slate-50 rounded p-3 mt-2 overflow-auto max-h-72">{JSON.stringify({ ...p.ai_analysis, reference_image: p.ai_analysis.reference_image ? "[stored image]" : undefined }, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
