"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, downloadDocument } from "@/lib/api";
import { TechPackEditor } from "@/components/TechPackEditor";

const POM = ["Chest", "Body Length", "Shoulder", "Sleeve Length", "Neck Width", "Cuff", "Waist", "Hip", "Inseam", "Thigh", "Bottom Opening"];
const SIZES = ["XS", "S", "M", "L", "XL", "XXL"];
const BOM_TYPES = ["fabric", "trim", "button", "thread", "label", "packaging", "zipper", "interlining"];

export default function TechPack() {
  const [id, setId] = useState("");
  const [product, setProduct] = useState<any>(null);
  const [measurements, setMeasurements] = useState<any[]>([]);
  const [bom, setBom] = useState<any[]>([]);
  const [ai, setAi] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [mForm, setMForm] = useState<any>({ point_of_measure: "Chest", size: "M", value_cm: "", tolerance_cm: "" });
  const [bForm, setBForm] = useState<any>({ item_type: "fabric", name: "", specification: "", quantity_per_unit: "", unit: "kg" });

  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("id");
    if (q) { setId(q); load(q); }
  }, []);

  const load = async (pid: string) => {
    try {
      setProduct(await api(`/api/products/${pid}`));
      setMeasurements(await api(`/api/products/${pid}/measurements`));
      setBom(await api(`/api/products/${pid}/bom`));
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); }
  };

  const analyze = async (e: any) => {
    const file = e.target.files?.[0]; if (!file) return;
    setBusy(true); setMsg(null);
    try {
      const fd = new FormData(); fd.append("file", file);
      setAi(await api(`/api/products/${id}/analyze`, { method: "POST", body: fd }));
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  const acceptAi = async () => {
    if (!ai) return;
    setBusy(true);
    try {
      // Only send what the human confirms — nothing is auto-invented.
      await api(`/api/products/${id}/analyze/apply`, {
        method: "POST",
        body: JSON.stringify({
          ...ai,
          reviewed_by_user: true,
          reviewed_at: new Date().toISOString(),
          confirmed_garment_type: product?.garment_type || ai.garment_type_guess || null,
        }),
      });
      setMsg({ ok: true, text: "AI analysis saved as a reviewed draft. Now confirm garment type and add measurements manually." });
      load(id);
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  const addM = async () => {
    if (!mForm.value_cm) { setMsg({ ok: false, text: "Measurement value (cm) is required — it is never guessed." }); return; }
    try {
      await api(`/api/products/${id}/measurements`, { method: "POST", body: JSON.stringify({ ...mForm, value_cm: parseFloat(mForm.value_cm), tolerance_cm: mForm.tolerance_cm ? parseFloat(mForm.tolerance_cm) : null }) });
      setMForm({ ...mForm, value_cm: "", tolerance_cm: "" }); load(id);
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); }
  };

  const delM = async (mid: number) => { await api(`/api/products/${id}/measurements/${mid}`, { method: "DELETE" }); load(id); };

  const addB = async () => {
    if (!bForm.name) { setMsg({ ok: false, text: "BOM item name is required." }); return; }
    try {
      await api(`/api/products/${id}/bom`, { method: "POST", body: JSON.stringify({ ...bForm, quantity_per_unit: bForm.quantity_per_unit ? parseFloat(bForm.quantity_per_unit) : null }) });
      setBForm({ ...bForm, name: "", specification: "", quantity_per_unit: "" }); load(id);
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); }
  };

  const delB = async (bid: number) => { await api(`/api/products/${id}/bom/${bid}`, { method: "DELETE" }); load(id); };

  const genDoc = async (t: string) => {
    setBusy(true);
    try {
      const r = await api("/api/documents/generate", { method: "POST", body: JSON.stringify({ product_id: parseInt(id), doc_type: t }) });
      setMsg({ ok: true, text: `Generated ${r.title} — saved to your document library.` });
      await downloadDocument(r.id, r.title);
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  const revise = async () => { await api(`/api/products/${id}/revise`, { method: "POST" }); load(id); setMsg({ ok: true, text: "New revision started." }); };

  if (!id) return (
    <div className="max-w-xl mx-auto py-16 px-4">
      <h1 className="text-2xl font-bold">AI Tech Pack Generator</h1>
      <p className="text-sm text-slate-600 mt-2">Open an existing product or create a new one to begin.</p>
      <div className="flex gap-2 mt-4"><input className="border p-2 rounded flex-1" placeholder="Product ID" onChange={e => setId(e.target.value)} /><button className="px-4 py-2 bg-teal-700 text-white rounded" onClick={() => load(id)}>Load</button></div>
      <Link href="/products/new" className="inline-block mt-3 text-teal-700 underline text-sm">+ Create new product</Link>
    </div>
  );

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{product?.name || "Loading…"}</h1>
          <p className="text-sm text-slate-600 capitalize">{product?.garment_type} · {product?.status} · Revision {product?.revision}</p>
        </div>
        <div className="flex gap-2 text-sm">
          <button onClick={revise} className="px-3 py-1.5 border rounded">New revision</button>
          <Link href="/library" className="px-3 py-1.5 border rounded">Library</Link>
        </div>
      </div>

      {msg && <div className={`mt-4 text-sm rounded p-3 border ${msg.ok ? "bg-teal-50 border-teal-200 text-teal-900" : "bg-red-50 border-red-200 text-red-800"}`}>{msg.text}</div>}

      <section className="bg-white p-5 rounded-lg border shadow-sm mt-5">
        <h2 className="font-semibold">1 · Upload design reference</h2>
        <p className="text-xs text-slate-500 mt-1">AI describes visible components only. It never invents measurements — every figure below is entered by you.</p>
        <input type="file" accept="image/*" onChange={analyze} disabled={busy} className="mt-3 text-sm" />
        {ai && (
          <div className="mt-4 text-sm border rounded p-4 bg-slate-50">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`px-2 py-0.5 rounded text-xs font-medium ${ai.mode === "gemini" ? "bg-teal-700 text-white" : "bg-amber-200 text-amber-900"}`}>
                {ai.mode === "gemini" ? "Gemini vision reading" : "Development mode — manual entry"}
              </span>
              {ai.mode === "gemini" && <span className="text-xs text-slate-500">confidence {Math.round((ai.confidence || 0) * 100)}%</span>}
              {ai.error && <span className="text-xs text-red-700">{ai.error}</span>}
            </div>
            {ai.warning && <p className="mt-2 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">{ai.warning}</p>}
            {ai.garment_type_guess && <p className="mt-2">Suggested garment type: <strong>{ai.garment_type_guess}</strong> — confirm below before saving.</p>}
            {ai.components_detected?.length > 0 && <p className="mt-2"><span className="text-slate-500">Visible components:</span> {ai.components_detected.join(", ")}</p>}
            {ai.components_needs_review?.length > 0 && <p className="mt-1 text-amber-800"><span>Needs your confirmation:</span> {ai.components_needs_review.join(", ")}</p>}
            {ai.styling_notes && <p className="mt-2 text-slate-600">{ai.styling_notes}</p>}
            {ai.observations?.length > 0 && <ul className="mt-2 text-xs text-slate-600 list-disc pl-4 space-y-0.5">{ai.observations.map((o: string) => <li key={o}>{o}</li>)}</ul>}
            {ai.cannot_determine?.length > 0 && <p className="mt-2 text-xs text-slate-500">Cannot be determined from the image: {ai.cannot_determine.join(", ")}. Enter these manually.</p>}
            <button onClick={acceptAi} disabled={busy} className="mt-3 px-3 py-1.5 bg-teal-700 text-white rounded text-sm disabled:opacity-60">Save as reviewed draft</button>
          </div>
        )}
      </section>

      <div className="grid lg:grid-cols-2 gap-5 mt-5">
        <section className="bg-white p-5 rounded-lg border shadow-sm">
          <h2 className="font-semibold">2 · Measurement chart (cm)</h2>
          <p className="text-xs text-slate-500 mt-1">Enter measured values taken from a physical sample or approved spec sheet.</p>
          <div className="mt-3 space-y-1">
            {measurements.length === 0 && <p className="text-sm text-slate-400">No measurements yet.</p>}
            {measurements.map((x: any) => (
              <div key={x.id} className="flex items-center justify-between text-sm border-b py-1.5">
                <span>{x.point_of_measure} — <strong>{x.size}</strong></span>
                <span className="tabular-nums">{x.value_cm} cm {x.tolerance_cm ? `± ${x.tolerance_cm}` : ""}
                  <button onClick={() => delM(x.id)} className="ml-3 text-red-500 text-xs">remove</button></span>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 mt-4 text-sm">
            <select className="border p-2 rounded" value={mForm.point_of_measure} onChange={e => setMForm({ ...mForm, point_of_measure: e.target.value })}>{POM.map(p => <option key={p}>{p}</option>)}</select>
            <select className="border p-2 rounded" value={mForm.size} onChange={e => setMForm({ ...mForm, size: e.target.value })}>{SIZES.map(s => <option key={s}>{s}</option>)}</select>
            <input type="number" step="0.1" className="border p-2 rounded" placeholder="Value cm *" value={mForm.value_cm} onChange={e => setMForm({ ...mForm, value_cm: e.target.value })} />
            <input type="number" step="0.1" className="border p-2 rounded" placeholder="Tolerance ±" value={mForm.tolerance_cm} onChange={e => setMForm({ ...mForm, tolerance_cm: e.target.value })} />
            <button onClick={addM} className="col-span-2 bg-slate-800 text-white py-2 rounded">Add measurement</button>
          </div>
        </section>

        <section className="bg-white p-5 rounded-lg border shadow-sm">
          <h2 className="font-semibold">3 · Bill of Materials</h2>
          <p className="text-xs text-slate-500 mt-1">Fabric, trims, stitching consumables and construction details per garment.</p>
          <div className="mt-3 space-y-1">
            {bom.length === 0 && <p className="text-sm text-slate-400">No BOM items yet.</p>}
            {bom.map((x: any) => (
              <div key={x.id} className="flex items-start justify-between text-sm border-b py-1.5 gap-2">
                <span><span className="text-xs uppercase text-slate-500">{x.item_type}</span> · {x.name} {x.specification && <span className="text-slate-500">— {x.specification}</span>}</span>
                <span className="tabular-nums whitespace-nowrap">{x.quantity_per_unit ?? "—"} {x.unit || ""}
                  <button onClick={() => delB(x.id)} className="ml-3 text-red-500 text-xs">remove</button></span>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 mt-4 text-sm">
            <select className="border p-2 rounded" value={bForm.item_type} onChange={e => setBForm({ ...bForm, item_type: e.target.value })}>{BOM_TYPES.map(t => <option key={t}>{t}</option>)}</select>
            <input className="border p-2 rounded" placeholder="Name *" value={bForm.name} onChange={e => setBForm({ ...bForm, name: e.target.value })} />
            <input className="border p-2 rounded col-span-2" placeholder="Specification (composition, count, color)" value={bForm.specification} onChange={e => setBForm({ ...bForm, specification: e.target.value })} />
            <input type="number" step="any" className="border p-2 rounded" placeholder="Qty per garment" value={bForm.quantity_per_unit} onChange={e => setBForm({ ...bForm, quantity_per_unit: e.target.value })} />
            <input className="border p-2 rounded" placeholder="Unit (kg, pcs, m)" value={bForm.unit} onChange={e => setBForm({ ...bForm, unit: e.target.value })} />
            <button onClick={addB} className="col-span-2 bg-slate-800 text-white py-2 rounded">Add BOM item</button>
          </div>
        </section>
      </div>

      <div className="mt-5">
        <TechPackEditor productId={id} />
      </div>

      <section className="bg-white p-5 rounded-lg border shadow-sm mt-5">
        <h2 className="font-semibold">4 · Export documents</h2>
        <p className="text-xs text-slate-500 mt-1">Generated files are saved to your document library and downloaded immediately.</p>
        <div className="flex flex-wrap gap-2 mt-3">
          <button onClick={() => genDoc("techpack_pdf")} disabled={busy} className="px-3 py-2 bg-teal-700 text-white rounded text-sm disabled:opacity-60">Tech Pack PDF</button>
          <button onClick={() => genDoc("techpack_excel")} disabled={busy} className="px-3 py-2 border rounded text-sm disabled:opacity-60">Tech Pack Excel</button>
          <button onClick={() => genDoc("bom_excel")} disabled={busy} className="px-3 py-2 border rounded text-sm disabled:opacity-60">BOM Excel</button>
          <button onClick={() => genDoc("measurement_excel")} disabled={busy} className="px-3 py-2 border rounded text-sm disabled:opacity-60">Measurement Excel</button>
          <Link href={`/calculators/fabric?product=${id}`} className="px-3 py-2 border rounded text-sm">Fabric consumption</Link>
          <Link href={`/calculators/costing?product=${id}`} className="px-3 py-2 border rounded text-sm">Costing / FOB</Link>
        </div>
      </section>
    </div>
  );
}
