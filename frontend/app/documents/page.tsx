"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, downloadDocument } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

const LABELS: Record<string, string> = {
  techpack_pdf: "Tech Pack PDF (full)",
  techpack_excel: "Tech Pack (Excel)",
  costing_excel: "Costing sheet (Excel)",
  bom_excel: "BOM (Excel)",
  measurement_excel: "Measurement chart (Excel)",
};

export default function Documents() {
  const { user, loading } = useAuth();
  const [docs, setDocs] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const load = () => api("/api/documents").then(setDocs).catch((e: any) => setErr(String(e.message)));
  useEffect(() => { if (user) load(); }, [user]);

  const download = async (d: any) => {
    try { await downloadDocument(d.id, d.title); } catch { setErr("Download failed"); }
  };
  const dup = async (id: number) => { await api(`/api/documents/${id}/duplicate`, { method: "POST" }); load(); };
  const del = async (id: number) => { if (!confirm("Delete this document?")) return; await api(`/api/documents/${id}`, { method: "DELETE" }); load(); };

  if (loading) return <div className="max-w-5xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user) return <div className="max-w-xl mx-auto px-4 py-16 text-sm text-slate-600">Please <Link href="/login" className="text-teal-700 underline">login</Link> to view documents.</div>;

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold">Document Management</h1>
      <p className="text-sm text-slate-600">Generated tech packs, costing sheets, BOMs and measurement charts.</p>
      {err && <p className="text-sm text-red-600 mt-3">{err}</p>}
      {docs.length === 0 ? (
        <div className="bg-white border rounded-lg p-8 mt-6 text-center text-sm text-slate-500">
          No documents yet. Generate one from a <Link href="/library" className="text-teal-700 underline">product tech pack</Link> or the <Link href="/calculators/costing" className="text-teal-700 underline">costing calculator</Link>.
        </div>
      ) : (
        <div className="bg-white border rounded-lg mt-5 divide-y">
          {docs.map(d => (
            <div key={d.id} className="p-4 flex flex-wrap items-center gap-3 text-sm">
              <div className="min-w-0 flex-1">
                <div className="font-medium truncate">{d.title}</div>
                <div className="text-xs text-slate-500">{LABELS[d.doc_type] || d.doc_type} · {d.created_at}{d.product_id ? ` · product #${d.product_id}` : ""}</div>
              </div>
              <button onClick={() => download(d)} className="px-3 py-1.5 bg-teal-700 text-white rounded">Download</button>
              <button onClick={() => dup(d.id)} className="px-3 py-1.5 border rounded">Duplicate</button>
              <button onClick={() => del(d.id)} className="px-3 py-1.5 border rounded text-red-600">Delete</button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
