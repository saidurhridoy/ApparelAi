"use client";
import { useEffect, useState } from "react";
import { api, downloadDocument } from "@/lib/api";

const GARMENTS = [
  { id: "polo", label: "Polo shirt (knit)" },
  { id: "tshirt", label: "T-shirt (knit)" },
  { id: "shirt", label: "Basic shirt (woven)" },
  { id: "trouser", label: "Trouser (woven)" },
];
const SIZES = ["XS", "S", "M", "L", "XL", "XXL"];

const numericFields: { k: string; label: string; help?: string }[] = [
  { k: "gsm", label: "GSM (g/m²)" },
  { k: "fabric_width_cm", label: "Fabric width (cm)" },
  { k: "body_length_cm", label: "Body length (cm)", help: "HPS to hem" },
  { k: "chest_width_cm", label: "Chest width, flat (cm)", help: "1/2 chest; doubled automatically" },
  { k: "sleeve_length_cm", label: "Sleeve length (cm)" },
  { k: "sleeve_width_cm", label: "Sleeve width, flat (cm)" },
  { k: "marker_efficiency_pct", label: "Marker efficiency (%)" },
  { k: "wastage_pct", label: "Wastage (%)" },
];

export default function FabricCalc() {
  const [f, setF] = useState<any>({
    garment_type: "polo", workflow: "knit", gsm: 200, fabric_width_cm: 150,
    marker_efficiency_pct: 85, wastage_pct: 3, body_length_cm: 70, chest_width_cm: 50,
    sleeve_length_cm: 20, sleeve_width_cm: 18,
  });
  const [rows, setRows] = useState<any[]>([{ size: "M", quantity: 1000 }]);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [productId, setProductId] = useState("");

  const [prefill, setPrefill] = useState("");

  // When opened from a product, prefill dimensions from that product's own
  // measurement chart (values the merchandiser already entered — never guessed).
  useEffect(() => {
    const pid = new URLSearchParams(window.location.search).get("product");
    if (!pid) return;
    setProductId(pid);
    api(`/api/products/${pid}/measurements`).then((ms: any[]) => {
      const pick = (labels: string[]) => {
        const hit = ms.find(m => labels.some(l => String(m.point_of_measure || "").toLowerCase().includes(l)) && m.value_cm);
        return hit ? Number(hit.value_cm) : undefined;
      };
      const body = pick(["body length", "length"]);
      const chest = pick(["chest", "1/2 chest", "half chest"]);
      const sleeveL = pick(["sleeve length"]);
      const sleeveW = pick(["sleeve width", "sleeve opening", "bicep"]);
      const next: any = {};
      if (body) next.body_length_cm = body;
      if (chest) next.chest_width_cm = chest;
      if (sleeveL) next.sleeve_length_cm = sleeveL;
      if (sleeveW) next.sleeve_width_cm = sleeveW;
      if (Object.keys(next).length) {
        setF((prev: any) => ({ ...prev, ...next }));
        setPrefill(`Prefilled ${Object.keys(next).length} dimension(s) from the product measurement chart. Review before calculating.`);
      }
    }).catch(() => {});
  }, []);

  const calc = async (e: any) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const breakdown = rows
        .filter(r => Number(r.quantity) > 0)
        .map(r => ({ size: r.size, quantity: Number(r.quantity) }));
      if (breakdown.length === 0) throw new Error("Enter a quantity for at least one size.");
      setResult(await api("/api/calculators/fabric", {
        method: "POST",
        body: JSON.stringify({ ...f, size_breakdown: breakdown }),
      }));
    } catch (e: any) {
      setResult(null);
      setErr(e?.status === 401
        ? "Sign in to run the calculation on your own account — it takes a few seconds and stays free."
        : String(e.message));
    } finally { setBusy(false); }
  };

  const exportPdf = async () => {
    if (!productId) { setErr("Open this calculator from a product tech pack to export into a document."); return; }
    setBusy(true); setErr("");
    try {
      const r = await api("/api/documents/generate", {
        method: "POST",
        body: JSON.stringify({
          product_id: parseInt(productId),
          doc_type: "techpack_pdf",
          fabric: { ...f, size_breakdown: rows.filter(x => Number(x.quantity) > 0).map(x => ({ size: x.size, quantity: Number(x.quantity) })) },
        }),
      });
      await downloadDocument(r.id, r.title);
    } catch (e: any) { setErr(String(e.message)); } finally { setBusy(false); }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold">Fabric Consumption Calculator</h1>
      <p className="text-sm text-slate-600">Knit weight method and woven marker-length method — every input and formula is shown.</p>
      <p className="mt-2 text-xs text-slate-500">
        Free to use, no account needed. Sign in only if you want to save the result to a product or export a document.
      </p>
      {prefill && <p className="mt-2 text-xs bg-teal-50 border border-teal-200 text-teal-900 rounded p-2">{prefill}</p>}

      <div className="grid lg:grid-cols-5 gap-5 mt-5">
        <form onSubmit={calc} className="lg:col-span-3 bg-white p-5 rounded-lg border shadow-sm text-sm">
          <div className="grid sm:grid-cols-3 gap-3">
            <label className="flex flex-col gap-1">Garment
              <select className="border p-2 rounded" value={f.garment_type} onChange={e => {
                const g = e.target.value;
                setF({ ...f, garment_type: g, workflow: g === "shirt" || g === "trouser" ? "woven" : "knit" });
              }}>{GARMENTS.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
            </label>
            <label className="flex flex-col gap-1">Workflow
              <select className="border p-2 rounded" value={f.workflow} onChange={e => setF({ ...f, workflow: e.target.value })}>
                <option value="knit">Knit</option><option value="woven">Woven</option>
              </select>
            </label>
            <label className="flex flex-col gap-1">GSM (g/m²)
              <input type="number" step="any" min="1" required className="border p-2 rounded" value={f.gsm} onChange={e => setF({ ...f, gsm: e.target.value })} />
            </label>
            {numericFields.slice(1).map(n => (
              <label key={n.k} className="flex flex-col gap-1">{n.label}
                <input type="number" step="any" min="0" required className="border p-2 rounded" value={f[n.k]} onChange={e => setF({ ...f, [n.k]: e.target.value })} />
                {n.help && <span className="text-[11px] text-slate-500">{n.help}</span>}
              </label>
            ))}
          </div>

          <div className="mt-5">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Size breakdown</h2>
              <button type="button" onClick={() => setRows([...rows, { size: "L", quantity: 0 }])} className="text-xs px-2 py-1 border rounded">+ Add size</button>
            </div>
            <div className="mt-2 space-y-2">
              {rows.map((r, i) => (
                <div key={i} className="flex gap-2 items-center">
                  <select className="border p-2 rounded w-24" value={r.size} onChange={e => setRows(rows.map((x, j) => j === i ? { ...x, size: e.target.value } : x))}>
                    {SIZES.map(s => <option key={s}>{s}</option>)}
                  </select>
                  <input type="number" min="0" className="border p-2 rounded flex-1" placeholder="Quantity" value={r.quantity} onChange={e => setRows(rows.map((x, j) => j === i ? { ...x, quantity: e.target.value } : x))} />
                  {rows.length > 1 && <button type="button" onClick={() => setRows(rows.filter((_, j) => j !== i))} className="text-red-600 text-xs px-2">remove</button>}
                </div>
              ))}
            </div>
            <p className="text-xs text-slate-500 mt-2">Total: {rows.reduce((s, r) => s + (Number(r.quantity) || 0), 0)} pcs</p>
          </div>

          <button disabled={busy} className="mt-4 w-full bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white py-2.5 rounded font-medium">
            {busy ? "Calculating…" : "Calculate consumption"}
          </button>
        </form>

        <div className="lg:col-span-2 space-y-4">
          {err && (
            <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-3 break-words">
              {err}
              {err.includes("Sign in") && (
                <div className="mt-2 flex gap-3 text-xs">
                  <a href="/login" className="font-semibold underline">Log in</a>
                  <a href="/register" className="font-semibold underline">Create a free account</a>
                </div>
              )}
            </div>
          )}
          {!result && <div className="bg-white p-5 rounded-lg border text-sm text-slate-500">Results appear here: net fabric, required fabric after marker efficiency and wastage, and yards / lbs.</div>}
          {result && (<>
            <div className="bg-teal-700 text-white p-5 rounded-lg">
              <div className="text-xs uppercase tracking-wide opacity-80">Required fabric (incl. wastage)</div>
              <div className="text-3xl font-bold mt-1">{result.required_kg} kg</div>
              <div className="text-sm opacity-90 mt-1">{result.required_m} m · {result.required_yards} yd · {result.required_lbs} lb</div>
              <div className="text-xs opacity-80 mt-2 capitalize">{result.method.replace(/_/g, " ")} · {result.total_pieces} pcs</div>
            </div>
            <div className="bg-white p-4 rounded-lg border text-sm grid grid-cols-2 gap-3">
              <div><div className="text-xs text-slate-500">Net fabric</div><div className="font-semibold">{result.net_kg} kg</div></div>
              <div><div className="text-xs text-slate-500">Net length</div><div className="font-semibold">{result.net_m} m</div></div>
              <div><div className="text-xs text-slate-500">Per garment</div><div className="font-semibold">{result.per_piece} {result.per_piece_unit}</div></div>
              <div><div className="text-xs text-slate-500">Pieces / width</div><div className="font-semibold">{result.pieces_per_width}</div></div>
            </div>
            {result.per_size?.length > 0 && (
              <div className="bg-white rounded-lg border text-sm overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-slate-50 text-left text-xs text-slate-500"><tr><th className="p-2">Size</th><th>Qty</th><th>Net / pc</th><th>Gross / pc</th><th className="p-2">Gross total</th></tr></thead>
                  <tbody>{result.per_size.map((s: any) => (
                    <tr key={s.size} className="border-t"><td className="p-2">{s.size}</td><td>{s.quantity}</td><td>{s.net_per_piece}</td><td>{s.gross_per_piece}</td><td className="p-2">{s.gross_total} {s.unit}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </>)}
        </div>
      </div>

      {result && (
        <div className="grid lg:grid-cols-2 gap-4 mt-5">
          <div className="bg-white p-4 rounded-lg border text-sm">
            <h3 className="font-semibold">Assumptions</h3>
            <ul className="mt-2 text-xs text-slate-600 list-disc pl-4 space-y-1">{result.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul>
          </div>
          <div className="bg-white p-4 rounded-lg border text-sm">
            <h3 className="font-semibold">Formulas</h3>
            <ul className="mt-2 text-xs text-slate-600 list-disc pl-4 space-y-1">{result.formulas.map((a: string) => <li key={a}>{a}</li>)}</ul>
            <button onClick={exportPdf} disabled={busy} className="mt-3 px-3 py-2 border rounded text-sm disabled:opacity-60">Attach to tech pack PDF</button>
            {!productId && <p className="text-[11px] text-slate-500 mt-1">Open from a product tech pack to attach the result to its PDF.</p>}
          </div>
        </div>
      )}
    </div>
  );
}
