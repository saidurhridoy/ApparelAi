"use client";
// Structured tech pack editor: style summary, size matrix, colourways,
// cutting plan, sewing operation bulletin, finishing/packing, quality plan and
// the production material requirement.
//
// Everything is recomputed locally (same formulas as the backend engine) so the
// merchandiser sees gross order quantities, SAM and cost per piece while typing.
// The server recomputes on save and again at export, so the document can never
// drift from the numbers shown here.

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, downloadDocument } from "@/lib/api";
import { AiDraftPanel } from "./AiDraftPanel";

const SIZES = ["XS", "S", "M", "L", "XL", "XXL"];
const TABS = [
  ["summary", "1 · Style summary"],
  ["materials", "2 · Materials"],
  ["cutting", "3 · Cutting"],
  ["sewing", "4 · Sewing"],
  ["finishing", "5 · Finishing"],
  ["qc", "6 · Quality"],
] as const;

const MATERIAL_GROUPS = [
  ["fabric", "Fabric"],
  ["trim", "Trims"],
  ["thread", "Thread & consumables"],
  ["label", "Labels & branding"],
  ["packaging", "Packing"],
] as const;

const n = (v: any, d = 0) => {
  const x = parseFloat(v);
  return Number.isFinite(x) ? x : d;
};

export function TechPackEditor({ productId }: { productId: string }) {
  const [data, setData] = useState<any>(null);
  const [spec, setSpec] = useState<any>(null);
  const [tab, setTab] = useState<string>("summary");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const r = await api(`/api/products/${productId}/techpack`);
        setData(r);
        setSpec(r.techpack || {});
      } catch (e: any) {
        setMsg({ ok: false, text: String(e.message || e) });
      }
    })();
  }, [productId]);

  const update = (patch: any) => {
    setSpec((s: any) => ({ ...s, ...patch }));
    setDirty(true);
  };
  const updateIn = (section: string, patch: any) => {
    setSpec((s: any) => ({ ...s, [section]: { ...(s[section] || {}), ...patch } }));
    setDirty(true);
  };

  // -------- live maths (mirrors backend/app/techpack_service.py) --------
  const qty = useMemo(() => {
    const matrix = (spec?.size_breakdown || []).reduce((a: number, r: any) => a + n(r.qty), 0);
    return matrix || Math.max(1, n(spec?.summary?.order_qty, 1));
  }, [spec]);

  const materialRows = useMemo(() => {
    return (spec?.materials || []).map((m: any) => {
      const net = n(m.qty_per_pc) * qty;
      const gross = net * (1 + n(m.wastage_pct) / 100);
      const cost = gross * n(m.unit_price_usd);
      return { ...m, net, gross, cost };
    });
  }, [spec, qty]);

  const materialTotal = materialRows.reduce((a: number, r: any) => a + r.cost, 0);

  const maths = useMemo(() => {
    const sum = (ops: any[], key: string) => (ops || []).reduce((a, o) => a + n(o[key]), 0);
    const cutLay = sum(spec?.cutting?.operations, "standard_time_min");
    const pcsPerLay = Math.max(1, n(spec?.cutting?.cut_qty_per_lay, 1));
    const cutting = cutLay / pcsPerLay;
    const sewing = sum(spec?.sewing?.operations, "sam_min");
    const finishing = sum(spec?.finishing?.operations, "sam_min");
    const total = cutting + sewing + finishing;
    const operators = Math.max(1, n(spec?.sewing?.operators, 1));
    const eff = Math.min(100, Math.max(1, n(spec?.sewing?.line_efficiency_pct, 65)));
    const perHour = sewing > 0 ? (60 / sewing) * operators * (eff / 100) : 0;
    return { cutLay, cutting, sewing, finishing, total, perHour, lineHours: perHour ? qty / perHour : 0 };
  }, [spec, qty]);

  // -------- actions --------
  const loadTemplate = async (overwrite = false) => {
    setBusy(true); setMsg(null);
    try {
      const r = await api(`/api/products/${productId}/techpack/template`, {
        method: "POST",
        body: JSON.stringify({ garment_type: data?.garment_type || "polo", quantity: qty || 1000, overwrite }),
      });
      setData(r); setSpec(r.techpack); setDirty(false);
      setMsg({ ok: true, text: "Starter pack loaded. Edit every value against your own style sheet, then save." });
    } catch (e: any) {
      if (String(e.message).includes("already has a tech pack")) {
        if (confirm("This product already has a tech pack. Replace it with a fresh starter template?")) {
          return loadTemplate(true);
        }
      }
      setMsg({ ok: false, text: String(e.message) });
    } finally { setBusy(false); }
  };

  const save = async () => {
    setBusy(true); setMsg(null);
    try {
      const r = await api(`/api/products/${productId}/techpack`, {
        method: "PUT", body: JSON.stringify({ techpack: spec }),
      });
      setData(r); setSpec(r.techpack); setDirty(false);
      setMsg({ ok: true, text: "Tech pack saved." });
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  const exportDoc = async (doc_type: string) => {
    if (dirty) { setMsg({ ok: false, text: "Save the tech pack first so the export matches what you see." }); return; }
    setBusy(true); setMsg(null);
    try {
      const r = await api("/api/documents/generate", {
        method: "POST", body: JSON.stringify({ product_id: parseInt(productId), doc_type }),
      });
      setMsg({ ok: true, text: `Generated ${r.title}` });
      await downloadDocument(r.id, r.title);
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); } finally { setBusy(false); }
  };

  if (!spec) return <p className="text-sm text-slate-500">{msg?.text || "Loading tech pack…"}</p>;

  const s = spec.summary || {};
  const catTotals: Record<string, number> = {};
  materialRows.forEach((r: any) => { catTotals[r.category || "trim"] = (catTotals[r.category || "trim"] || 0) + r.cost; });

  return (
    <section className="bg-white rounded-lg border shadow-sm">
      <header className="border-b px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold">Technical pack</h2>
          <p className="text-xs text-slate-500">
            {s.style_name || "Untitled style"} · order <strong>{qty.toLocaleString()} pcs</strong> ·{" "}
            {maths.total.toFixed(2)} SAM/pc · output {maths.perHour.toFixed(0)} pcs/h · materials{" "}
            ${materialTotal.toLocaleString(undefined, { maximumFractionDigits: 2 })}
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-sm">
          <button onClick={() => loadTemplate(false)} disabled={busy}
                  className="px-3 py-1.5 border rounded disabled:opacity-60">
            {spec.materials?.length ? "Reload template" : "Load starter pack"}
          </button>
          <button onClick={save} disabled={busy || !dirty}
                  className="px-3 py-1.5 bg-slate-800 text-white rounded disabled:opacity-40">
            {dirty ? "Save changes" : "Saved"}
          </button>
          <button onClick={() => exportDoc("techpack_pdf")} disabled={busy}
                  className="px-3 py-1.5 bg-teal-700 text-white rounded disabled:opacity-60">Full tech pack PDF</button>
          <button onClick={() => exportDoc("techpack_excel")} disabled={busy}
                  className="px-3 py-1.5 border rounded disabled:opacity-60">Tech pack Excel</button>
        </div>
      </header>

      {msg && (
        <div className={`mx-5 mt-4 text-sm rounded p-3 border ${msg.ok ? "bg-teal-50 border-teal-200 text-teal-900" : "bg-amber-50 border-amber-200 text-amber-900"}`}>
          {msg.text}
        </div>
      )}

      <div className="px-5 pt-4">
        <AiDraftPanel
          productId={productId}
          garmentType={data?.garment_type}
          quantity={qty}
          onNotice={setMsg}
          onConfirmed={(r: any) => { setData(r); setSpec(r.techpack); setDirty(false); }}
        />
      </div>

      <nav className="flex gap-1 overflow-x-auto px-3 pt-3 text-sm">
        {TABS.map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)}
                  className={`whitespace-nowrap px-3 py-2 rounded-t ${tab === id ? "bg-slate-800 text-white" : "hover:bg-slate-100"}`}>
            {label}
          </button>
        ))}
      </nav>

      <div className="p-5 space-y-6">
        {/* ---------------------------------------------------------- summary */}
        {tab === "summary" && (
          <>
            <div className="grid sm:grid-cols-2 gap-3 text-sm">
              {[
                ["style_no", "Style no."], ["style_name", "Style name"], ["buyer", "Buyer"],
                ["season", "Season"], ["factory", "Factory / unit"], ["merchandiser", "Merchandiser"],
                ["ship_date", "Ship date"], ["size_range", "Size range"], ["fabric_main", "Main fabric"],
                ["gsm", "Fabric weight (gsm)"], ["wash", "Wash / finish"],
                ["packing_method", "Packing method"], ["country_of_origin", "Country of origin"],
              ].map(([k, label]) => (
                <label key={k} className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">{label}</span>
                  <input className="border p-2 rounded" value={s[k] ?? ""}
                         onChange={(e) => updateIn("summary", { [k]: e.target.value })} />
                </label>
              ))}
              <label className="flex flex-col gap-1">
                <span className="text-xs text-slate-500">Order quantity (pcs)</span>
                <input type="number" className="border p-2 rounded" value={s.order_qty ?? ""}
                       onChange={(e) => updateIn("summary", { order_qty: n(e.target.value) })} />
              </label>
            </div>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-xs text-slate-500">Construction / styling remarks</span>
              <textarea rows={3} className="border p-2 rounded" value={s.remarks ?? ""}
                        onChange={(e) => updateIn("summary", { remarks: e.target.value })} />
            </label>

            <div>
              <h3 className="font-medium text-sm">Size matrix</h3>
              <p className="text-xs text-slate-500">Quantities per size drive the order total used for every material gross-up.</p>
              <div className="flex flex-wrap gap-2 mt-2 text-sm">
                {SIZES.map((size) => {
                  const row = (spec.size_breakdown || []).find((r: any) => r.size === size);
                  return (
                    <label key={size} className="flex flex-col gap-1 w-20">
                      <span className="text-xs text-slate-500">{size}</span>
                      <input type="number" className="border p-2 rounded" value={row?.qty ?? ""} placeholder="0"
                             onChange={(e) => {
                               const others = (spec.size_breakdown || []).filter((r: any) => r.size !== size);
                               const next = [...others, { size, qty: n(e.target.value) }].filter((r: any) => n(r.qty) > 0);
                               update({ size_breakdown: next });
                             }} />
                    </label>
                  );
                })}
              </div>
              <p className="text-xs text-slate-600 mt-2">Order total: <strong>{qty.toLocaleString()} pcs</strong></p>
            </div>

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-medium text-sm">Colourways</h3>
                  <p className="text-xs text-slate-500">
                    Colour name, Pantone / lab-dip code and allocation. These print on the tech pack cover with a
                    swatch chip; the hex value only drives the chip colour, never the bulk shade.
                  </p>
                </div>
                <button className="text-sm px-3 py-1.5 border rounded"
                        onClick={() => update({ colorways: [...(spec.colorways || []), { name: "", code: "", qty: 0, hex: "", notes: "" }] })}>
                  + Add colour
                </button>
              </div>
              {(spec.colorways || []).length > 0 && (
                <div className="mt-3 space-y-2 text-sm">
                  {(spec.colorways || []).map((c: any, i: number) => {
                    const setC = (patch: any) => update({
                      colorways: (spec.colorways || []).map((row: any, j: number) => (j === i ? { ...row, ...patch } : row)),
                    });
                    const removeC = () => update({ colorways: (spec.colorways || []).filter((_: any, j: number) => j !== i) });
                    return (
                      <div key={i} className="grid sm:grid-cols-12 gap-2 items-end border rounded p-2">
                        <label className="sm:col-span-3 flex flex-col gap-1">
                          <span className="text-xs text-slate-500">Colour</span>
                          <input className="border p-2 rounded" value={c.name ?? ""} onChange={(e) => setC({ name: e.target.value })} />
                        </label>
                        <label className="sm:col-span-3 flex flex-col gap-1">
                          <span className="text-xs text-slate-500">Pantone / code</span>
                          <input className="border p-2 rounded" value={c.code ?? ""} onChange={(e) => setC({ code: e.target.value })} />
                        </label>
                        <label className="sm:col-span-2 flex flex-col gap-1">
                          <span className="text-xs text-slate-500">Qty (pcs)</span>
                          <input type="number" className="border p-2 rounded" value={c.qty ?? ""} onChange={(e) => setC({ qty: n(e.target.value) })} />
                        </label>
                        <label className="sm:col-span-1 flex flex-col gap-1">
                          <span className="text-xs text-slate-500">Chip</span>
                          <input type="color" className="border p-1 rounded h-9" value={c.hex || "#cccccc"} onChange={(e) => setC({ hex: e.target.value })} />
                        </label>
                        <label className="sm:col-span-2 flex flex-col gap-1">
                          <span className="text-xs text-slate-500">Placement / notes</span>
                          <input className="border p-2 rounded" value={c.notes ?? ""} onChange={(e) => setC({ notes: e.target.value })} />
                        </label>
                        <button onClick={removeC} className="sm:col-span-1 text-xs px-2 py-2 border rounded text-red-700">Remove</button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}

        {/* -------------------------------------------------------- materials */}
        {tab === "materials" && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-medium text-sm">Production material requirement</h3>
                <p className="text-xs text-slate-500">
                  Gross qty = qty per garment × {qty.toLocaleString()} pcs × (1 + wastage %). Covers fabric, trims,
                  thread, labels and packing.
                </p>
              </div>
              <button className="text-sm px-3 py-1.5 border rounded"
                      onClick={() => update({ materials: [...(spec.materials || []), { category: "trim", item: "", specification: "", unit: "pcs", qty_per_pc: 0, wastage_pct: 2, unit_price_usd: 0 }] })}>
                + Add material
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-100">
                  <tr>
                    {["Category", "Item", "Specification", "Unit", "Qty/pc", "Waste %", "Gross", "Price USD", "Cost USD", ""].map((h) => (
                      <th key={h} className="text-left px-2 py-1.5 font-medium whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {materialRows.map((m: any, i: number) => (
                    <tr key={i} className="border-b align-top">
                      <td className="px-1 py-1">
                        <select className="border rounded p-1" value={m.category || "trim"}
                                onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, category: e.target.value }; update({ materials: next }); }}>
                          {MATERIAL_GROUPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                        </select>
                      </td>
                      <td className="px-1 py-1"><input className="border rounded p-1 w-32" value={m.item || ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, item: e.target.value }; update({ materials: next }); }} /></td>
                      <td className="px-1 py-1"><input className="border rounded p-1 w-56" value={m.specification || ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, specification: e.target.value }; update({ materials: next }); }} /></td>
                      <td className="px-1 py-1"><input className="border rounded p-1 w-16" value={m.unit || ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, unit: e.target.value }; update({ materials: next }); }} /></td>
                      <td className="px-1 py-1"><input type="number" step="any" className="border rounded p-1 w-20" value={m.qty_per_pc ?? ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, qty_per_pc: n(e.target.value) }; update({ materials: next }); }} /></td>
                      <td className="px-1 py-1"><input type="number" step="any" className="border rounded p-1 w-16" value={m.wastage_pct ?? ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, wastage_pct: n(e.target.value) }; update({ materials: next }); }} /></td>
                      <td className="px-2 py-1 tabular-nums whitespace-nowrap">{m.gross.toLocaleString(undefined, { maximumFractionDigits: 1 })} {m.unit}</td>
                      <td className="px-1 py-1"><input type="number" step="any" className="border rounded p-1 w-20" value={m.unit_price_usd ?? ""}
                            onChange={(e) => { const next = [...spec.materials]; next[i] = { ...m, unit_price_usd: n(e.target.value) }; update({ materials: next }); }} /></td>
                      <td className="px-2 py-1 tabular-nums whitespace-nowrap">${m.cost.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                      <td className="px-1 py-1"><button className="text-red-500"
                            onClick={() => update({ materials: spec.materials.filter((_: any, j: number) => j !== i) })}>remove</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid sm:grid-cols-2 gap-4 text-sm">
              <div className="border rounded p-3">
                <h4 className="font-medium">Cost by category</h4>
                <ul className="mt-1 space-y-0.5 text-xs">
                  {MATERIAL_GROUPS.map(([id, label]) => (
                    <li key={id} className="flex justify-between"><span>{label}</span>
                      <span className="tabular-nums">${(catTotals[id] || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}</span></li>
                  ))}
                </ul>
              </div>
              <div className="border rounded p-3 bg-slate-50">
                <div className="flex justify-between"><span>Total material cost</span><strong className="tabular-nums">${materialTotal.toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong></div>
                <div className="flex justify-between mt-1"><span>Per piece</span><strong className="tabular-nums">${(materialTotal / Math.max(1, qty)).toFixed(4)}</strong></div>
                <p className="text-[11px] text-slate-500 mt-2">Fabric, trims and packing only. CM, commercial and profit belong in the costing sheet.</p>
                <Link href={`/calculators/costing?product=${productId}`} className="text-teal-700 underline text-xs">Open costing / FOB →</Link>
              </div>
            </div>
          </>
        )}

        {/* ---------------------------------------------------------- cutting */}
        {tab === "cutting" && (
          <>
            <div className="grid sm:grid-cols-3 gap-3 text-sm">
              {[
                ["fabric_width_cm", "Fabric width (cm)"], ["marker_length_m", "Marker length (m)"],
                ["marker_efficiency_pct", "Marker efficiency (%)"], ["lay_plies", "Plies per lay"],
                ["lay_count", "Lays planned"], ["cut_qty_per_lay", "Pieces per lay"],
                ["relaxation_hours", "Relaxation (hours)"],
              ].map(([k, label]) => (
                <label key={k} className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">{label}</span>
                  <input type="number" step="any" className="border p-2 rounded" value={spec.cutting?.[k] ?? ""}
                         onChange={(e) => updateIn("cutting", { [k]: n(e.target.value) })} />
                </label>
              ))}
              <label className="flex flex-col gap-1 sm:col-span-3">
                <span className="text-xs text-slate-500">Spreading method</span>
                <input className="border p-2 rounded" value={spec.cutting?.spreading_method ?? ""}
                       onChange={(e) => updateIn("cutting", { spreading_method: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 sm:col-span-3">
                <span className="text-xs text-slate-500">Bundling & ticketing</span>
                <input className="border p-2 rounded" value={spec.cutting?.bundling ?? ""}
                       onChange={(e) => updateIn("cutting", { bundling: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 sm:col-span-3">
                <span className="text-xs text-slate-500">Fusing / interlining process</span>
                <input className="border p-2 rounded" value={spec.cutting?.fusing ?? ""}
                       onChange={(e) => updateIn("cutting", { fusing: e.target.value })} />
              </label>
            </div>

            <div>
              <div className="flex items-center justify-between">
                <h3 className="font-medium text-sm">Cutting operations</h3>
                <button className="text-sm px-3 py-1.5 border rounded"
                        onClick={() => updateIn("cutting", { operations: [...(spec.cutting?.operations || []), { seq: (spec.cutting?.operations?.length || 0) + 1, operation: "", equipment: "", standard_time_min: 0, control_point: "" }] })}>
                  + Add operation
                </button>
              </div>
              <p className="text-xs text-slate-500">Standard times are per lay. Per-piece cutting time = total lay minutes ÷ pieces per lay ({maths.cutting.toFixed(2)} min/pc).</p>
              <div className="overflow-x-auto mt-2">
                <table className="w-full text-xs">
                  <thead className="bg-slate-100"><tr>
                    {["#", "Operation", "Equipment", "Std min / lay", "Control point", ""].map((h) => (
                      <th key={h} className="text-left px-2 py-1.5 font-medium whitespace-nowrap">{h}</th>))}
                  </tr></thead>
                  <tbody>
                    {(spec.cutting?.operations || []).map((op: any, i: number) => {
                      const set = (patch: any) => {
                        const next = [...spec.cutting.operations]; next[i] = { ...op, ...patch };
                        updateIn("cutting", { operations: next });
                      };
                      return (
                        <tr key={i} className="border-b">
                          <td className="px-2 py-1 w-8">{op.seq ?? i + 1}</td>
                          <td className="px-1 py-1"><input className="border rounded p-1 w-56" value={op.operation || ""} onChange={(e) => set({ operation: e.target.value })} /></td>
                          <td className="px-1 py-1"><input className="border rounded p-1 w-44" value={op.equipment || ""} onChange={(e) => set({ equipment: e.target.value })} /></td>
                          <td className="px-1 py-1"><input type="number" step="any" className="border rounded p-1 w-20" value={op.standard_time_min ?? ""} onChange={(e) => set({ standard_time_min: n(e.target.value) })} /></td>
                          <td className="px-1 py-1"><input className="border rounded p-1 w-56" value={op.control_point || ""} onChange={(e) => set({ control_point: e.target.value })} /></td>
                          <td className="px-1 py-1"><button className="text-red-500" onClick={() => updateIn("cutting", { operations: spec.cutting.operations.filter((_: any, j: number) => j !== i) })}>remove</button></td>
                        </tr>
                      );
                    })}
                    <tr className="bg-slate-50 font-medium">
                      <td colSpan={3} className="px-2 py-1.5">Total per lay</td>
                      <td className="px-2 py-1.5 tabular-nums">{maths.cutLay.toFixed(2)}</td>
                      <td colSpan={2} className="px-2 py-1.5">= {maths.cutting.toFixed(2)} min/pc</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h3 className="font-medium text-sm">Cutting notes</h3>
              <textarea rows={4} className="w-full border p-2 rounded text-sm mt-1"
                        value={(spec.cutting?.notes || []).join("\n")}
                        onChange={(e) => updateIn("cutting", { notes: e.target.value.split("\n").filter(Boolean) })} />
              <p className="text-[11px] text-slate-500">One instruction per line. They print as bullets in the PDF.</p>
            </div>
          </>
        )}

        {/* ----------------------------------------------------------- sewing */}
        {tab === "sewing" && (
          <>
            <div className="grid sm:grid-cols-4 gap-3 text-sm">
              {[["operators", "Operators"], ["line_efficiency_pct", "Line efficiency (%)"]].map(([k, label]) => (
                <label key={k} className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">{label}</span>
                  <input type="number" step="any" className="border p-2 rounded" value={spec.sewing?.[k] ?? ""}
                         onChange={(e) => updateIn("sewing", { [k]: n(e.target.value) })} />
                </label>
              ))}
              <div className="sm:col-span-2 border rounded p-2 bg-slate-50 text-xs self-end">
                SAM <strong>{maths.sewing.toFixed(2)}</strong> min · output{" "}
                <strong>{maths.perHour.toFixed(0)}</strong> pcs/h ·{" "}
                <strong>{maths.lineHours.toFixed(0)}</strong> line hours for {qty.toLocaleString()} pcs
              </div>
              <label className="flex flex-col gap-1 sm:col-span-4">
                <span className="text-xs text-slate-500">Line layout</span>
                <input className="border p-2 rounded" value={spec.sewing?.layout ?? ""}
                       onChange={(e) => updateIn("sewing", { layout: e.target.value })} />
              </label>
            </div>

            <div>
              <div className="flex items-center justify-between">
                <h3 className="font-medium text-sm">Sewing operation bulletin</h3>
                <button className="text-sm px-3 py-1.5 border rounded"
                        onClick={() => updateIn("sewing", { operations: [...(spec.sewing?.operations || []), { seq: (spec.sewing?.operations?.length || 0) + 1, operation: "", machine: "", stitch_class: "301", spi: "12-14", seam_allowance_mm: "8", thread: "Poly 50/2", sam_min: 0, remarks: "" }] })}>
                  + Add operation
                </button>
              </div>
              <div className="overflow-x-auto mt-2">
                <table className="w-full text-xs">
                  <thead className="bg-slate-100"><tr>
                    {["#", "Operation", "Machine", "Stitch", "SPI", "S/A mm", "Thread", "SAM", "Remarks", ""].map((h) => (
                      <th key={h} className="text-left px-2 py-1.5 font-medium whitespace-nowrap">{h}</th>))}
                  </tr></thead>
                  <tbody>
                    {(spec.sewing?.operations || []).map((op: any, i: number) => {
                      const set = (patch: any) => {
                        const next = [...spec.sewing.operations]; next[i] = { ...op, ...patch };
                        updateIn("sewing", { operations: next });
                      };
                      const text = (k: string, w = "w-40", num = false) => (
                        <input className={`border rounded p-1 ${w}`} value={op[k] ?? ""} type={num ? "number" : "text"} step="any"
                               onChange={(e) => set({ [k]: num ? n(e.target.value) : e.target.value })} />
                      );
                      return (
                        <tr key={i} className="border-b">
                          <td className="px-2 py-1 w-8">{op.seq ?? i + 1}</td>
                          <td className="px-1 py-1">{text("operation", "w-52")}</td>
                          <td className="px-1 py-1">{text("machine", "w-40")}</td>
                          <td className="px-1 py-1">{text("stitch_class", "w-16")}</td>
                          <td className="px-1 py-1">{text("spi", "w-16")}</td>
                          <td className="px-1 py-1">{text("seam_allowance_mm", "w-16")}</td>
                          <td className="px-1 py-1">{text("thread", "w-24")}</td>
                          <td className="px-1 py-1">{text("sam_min", "w-16", true)}</td>
                          <td className="px-1 py-1">{text("remarks", "w-40")}</td>
                          <td className="px-1 py-1"><button className="text-red-500" onClick={() => updateIn("sewing", { operations: spec.sewing.operations.filter((_: any, j: number) => j !== i) })}>×</button></td>
                        </tr>
                      );
                    })}
                    <tr className="bg-slate-50 font-medium">
                      <td colSpan={7} className="px-2 py-1.5">Total SAM per garment</td>
                      <td className="px-2 py-1.5 tabular-nums">{maths.sewing.toFixed(2)}</td>
                      <td colSpan={2} />
                    </tr>
                  </tbody>
                </table>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">Stitch class per ISO 4915 — 301 lockstitch, 504 4-thread overlock, 516 5-thread overlock, 602 coverstitch, 304 bartack.</p>
            </div>
          </>
        )}

        {/* -------------------------------------------------------- finishing */}
        {tab === "finishing" && (
          <>
            <div>
              <div className="flex items-center justify-between">
                <h3 className="font-medium text-sm">Finishing operations</h3>
                <button className="text-sm px-3 py-1.5 border rounded"
                        onClick={() => updateIn("finishing", { operations: [...(spec.finishing?.operations || []), { seq: (spec.finishing?.operations?.length || 0) + 1, operation: "", machine: "", sam_min: 0 }] })}>
                  + Add operation
                </button>
              </div>
              <table className="w-full text-xs mt-2">
                <thead className="bg-slate-100"><tr>
                  {["#", "Operation", "Machine / station", "Min / pc", ""].map((h) => (
                    <th key={h} className="text-left px-2 py-1.5 font-medium">{h}</th>))}
                </tr></thead>
                <tbody>
                  {(spec.finishing?.operations || []).map((op: any, i: number) => {
                    const set = (patch: any) => {
                      const next = [...spec.finishing.operations]; next[i] = { ...op, ...patch };
                      updateIn("finishing", { operations: next });
                    };
                    return (
                      <tr key={i} className="border-b">
                        <td className="px-2 py-1 w-8">{op.seq ?? i + 1}</td>
                        <td className="px-1 py-1"><input className="border rounded p-1 w-72" value={op.operation || ""} onChange={(e) => set({ operation: e.target.value })} /></td>
                        <td className="px-1 py-1"><input className="border rounded p-1 w-52" value={op.machine || ""} onChange={(e) => set({ machine: e.target.value })} /></td>
                        <td className="px-1 py-1"><input type="number" step="any" className="border rounded p-1 w-20" value={op.sam_min ?? ""} onChange={(e) => set({ sam_min: n(e.target.value) })} /></td>
                        <td className="px-1 py-1"><button className="text-red-500" onClick={() => updateIn("finishing", { operations: spec.finishing.operations.filter((_: any, j: number) => j !== i) })}>remove</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="text-xs text-slate-600 mt-2">Finishing time: <strong>{maths.finishing.toFixed(2)} min/pc</strong></p>
            </div>

            <div className="grid sm:grid-cols-2 gap-3 text-sm">
              {[["poly_bag", "Poly bag"], ["carton", "Carton"], ["pcs_per_carton", "Pieces per carton"],
                ["shipping_marks", "Shipping marks"]].map(([k, label]) => (
                <label key={k} className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">{label}</span>
                  <input className="border p-2 rounded" value={spec.packing?.[k] ?? ""}
                         onChange={(e) => updateIn("packing", { [k]: e.target.value })} />
                </label>
              ))}
            </div>
          </>
        )}

        {/* -------------------------------------------------------------- qc */}
        {tab === "qc" && (
          <>
            <div className="grid sm:grid-cols-3 gap-3 text-sm">
              {[["inline_aql", "Inline inspection"], ["final_aql", "Final inspection"], ["critical_defects", "Critical defects"]].map(([k, label]) => (
                <label key={k} className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">{label}</span>
                  <input className="border p-2 rounded" value={spec.qc?.[k] ?? ""}
                         onChange={(e) => updateIn("qc", { [k]: e.target.value })} />
                </label>
              ))}
            </div>
            <div>
              <h3 className="font-medium text-sm">Control points</h3>
              <textarea rows={7} className="w-full border p-2 rounded text-sm mt-1"
                        value={(spec.qc?.points || []).join("\n")}
                        onChange={(e) => updateIn("qc", { points: e.target.value.split("\n").filter(Boolean) })} />
              <p className="text-[11px] text-slate-500">One check per line.</p>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
