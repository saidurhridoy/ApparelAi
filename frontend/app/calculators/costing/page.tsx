"use client";
import { useEffect, useState } from "react";
import { api, downloadDocument } from "@/lib/api";

const FIELDS: { k: string; label: string; step?: string }[] = [
  { k: "fabric_kg", label: "Fabric qty (kg)" },
  { k: "fabric_cost_per_kg", label: "Fabric rate / kg" },
  { k: "fabric_meters", label: "OR fabric qty (m)" },
  { k: "fabric_cost_per_meter", label: "OR fabric rate / m" },
  { k: "trims_cost", label: "Trims & accessories" },
  { k: "cutting_cost", label: "Cutting" },
  { k: "sewing_cost", label: "Sewing" },
  { k: "cm_cost", label: "OR direct CM (overrides cutting+sewing)" },
  { k: "printing_cost", label: "Printing" },
  { k: "embroidery_cost", label: "Embroidery" },
  { k: "washing_cost", label: "Washing" },
  { k: "finishing_cost", label: "Finishing" },
  { k: "packing_cost", label: "Packing" },
  { k: "commercial_pct", label: "Commercial expenses (%)" },
  { k: "wastage_pct", label: "Wastage (%)" },
  { k: "profit_pct", label: "Profit margin (%)" },
  { k: "quantity", label: "Order quantity (pcs)" },
  { k: "exchange_rate_bdt_per_usd", label: "Exchange rate (BDT per USD)" },
];

export default function CostingCalc() {
  const [f, setF] = useState<any>({ fabric_kg: 100, fabric_cost_per_kg: 5, fabric_meters: 0, fabric_cost_per_meter: 0, trims_cost: 50, cutting_cost: 100, sewing_cost: 200, cm_cost: 0, printing_cost: 0, embroidery_cost: 0, washing_cost: 0, finishing_cost: 0, packing_cost: 20, commercial_pct: 5, wastage_pct: 3, profit_pct: 10, quantity: 1000, currency: "USD", exchange_rate_bdt_per_usd: 120 });
  const [result, setResult] = useState<any>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [productId, setProductId] = useState("");

  useEffect(() => {
    const pid = new URLSearchParams(window.location.search).get("product");
    if (pid) setProductId(pid);
  }, []);

  const exportExcel = async () => {
    if (!result) return;
    setBusy(true); setErr("");
    try {
      // Send the raw inputs — the server re-runs the engine so exports can never
      // contain numbers that were not produced by the deterministic calculator.
      const body: any = { doc_type: "costing_excel", costing: { ...f } };
      if (productId) body.product_id = parseInt(productId);
      const r = await api("/api/documents/generate", { method: "POST", body: JSON.stringify(body) });
      await downloadDocument(r.id, r.title);
    } catch (e: any) { setErr(String(e.message)); } finally { setBusy(false); }
  };

  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const calc = async (e?: any) => {
    e?.preventDefault(); setErr(""); setBusy(true);
    try { setResult(await api("/api/calculators/costing", { method: "POST", body: JSON.stringify(f) })); }
    catch (e: any) {
      setErr(e?.status === 401
        ? "Sign in to run the calculation on your own account — it takes a few seconds and stays free."
        : String(e.message));
    } finally { setBusy(false); }
  };
  // $ is the headline FOB figure for this industry; the BDT equivalent is shown
  // underneath as a reference conversion so a local team can sanity-check it.
  const usdPerPiece = result ? result.fob_per_piece_usd : 0;
  const lines = result ? [
    ["Fabric", result.fabric_total, result.fabric_basis],
    ["Trims & accessories", result.trims_total, ""],
    ["CM (cutting + sewing)", result.cm_total, ""],
    ["Printing", result.printing_total, ""],
    ["Embroidery", result.embroidery_total, ""],
    ["Washing", result.washing_total, ""],
    ["Finishing", result.finishing_total, ""],
    ["Packing", result.packing_total, ""],
  ] : [];

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold">Garment Costing & FOB Calculator</h1>
      <p className="text-sm text-slate-600">Deterministic engine — every figure traceable to a formula, in BDT and USD.</p>
      <p className="mt-2 text-xs text-slate-500">
        Free to use, no account needed. Sign in only if you want to save the costing or export Excel.
      </p>
      <div className="grid lg:grid-cols-5 gap-6 mt-5">
        <form onSubmit={calc} className="lg:col-span-3 bg-white p-5 rounded-lg border shadow-sm text-sm grid sm:grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 sm:col-span-2">Currency you are typing costs in
            <select className="border p-2 rounded" value={f.currency} onChange={e => set("currency", e.target.value)}>
              <option value="USD">USD ($)</option><option value="BDT">BDT (৳)</option>
            </select>
            <span className="text-[11px] text-slate-500">FOB is always reported in $. Switch to BDT if your rates are in taka — the USD figure is converted.</span>
          </label>
          {FIELDS.map(n => (
            <label key={n.k} className="flex flex-col gap-1">{n.label}
              <input type="number" step="any" min="0" className="border p-2 rounded" value={f[n.k]} onChange={e => set(n.k, e.target.value)} />
            </label>
          ))}
          <button disabled={busy} className="sm:col-span-2 bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white py-2.5 rounded font-medium mt-1">{busy ? "Calculating…" : "Calculate FOB"}</button>
        </form>

        <div className="lg:col-span-2 space-y-4">
          {err && (
            <div className="text-red-600 text-sm break-words">
              {err}
              {err.includes("Sign in") && (
                <div className="mt-2 flex gap-3 text-xs">
                  <a href="/login" className="font-semibold underline">Log in</a>
                  <a href="/register" className="font-semibold underline">Create a free account</a>
                </div>
              )}
            </div>
          )}
          {!result && <div className="bg-white p-5 rounded-lg border text-sm text-slate-500">Enter costs and press calculate. Results appear here with a full breakdown.</div>}
          {result && (<>
            <div className="bg-teal-700 text-white p-5 rounded-lg">
              <div className="text-xs uppercase tracking-wide opacity-80">Estimated FOB price per piece</div>
              <div className="text-3xl font-bold mt-1">${usdPerPiece.toFixed(2)}</div>
              <div className="text-xs mt-1 opacity-75">USD · per piece</div>
              <div className="mt-3 border-t border-white/20 pt-2 text-sm opacity-90">
                Order FOB total: <strong>${result.fob_total_usd.toLocaleString(undefined, { maximumFractionDigits: 2 })}</strong>
              </div>
              <div className="text-xs mt-1 opacity-75">
                BDT reference: ৳{result.fob_per_piece_bdt.toFixed(2)}/pc · ৳{result.fob_total_bdt.toLocaleString(undefined, { maximumFractionDigits: 0 })} total
              </div>
            </div>
            <div className="bg-white p-4 rounded-lg border text-sm">
              <h3 className="font-semibold mb-2">Cost breakdown ({result.currency})</h3>
              <p className="text-[11px] text-slate-500 -mt-1 mb-1">Entered in {f.currency}; FOB is quoted in USD.</p>
              <table className="w-full">
                <tbody>{lines.map(([l, v]: any) => (<tr key={l} className="border-t"><td className="py-1.5">{l}</td><td className="text-right tabular-nums">{Number(v).toFixed(2)}</td></tr>))}</tbody>
              </table>
              <dl className="mt-2 text-xs space-y-1 text-slate-600">
                <div className="flex justify-between border-t pt-1"><dt>Subtotal</dt><dd>{result.subtotal.toFixed(2)}</dd></div>
                <div className="flex justify-between"><dt>Commercial ({f.commercial_pct}%)</dt><dd>+{result.commercial_amount.toFixed(2)}</dd></div>
                <div className="flex justify-between"><dt>Wastage ({f.wastage_pct}%)</dt><dd>+{result.wastage_amount.toFixed(2)}</dd></div>
                <div className="flex justify-between"><dt>Profit ({f.profit_pct}%)</dt><dd>+{result.profit_amount.toFixed(2)}</dd></div>
                <div className="flex justify-between font-semibold text-slate-900 border-t pt-1"><dt>FOB total</dt><dd>{result.fob_total.toFixed(2)}</dd></div>
              </dl>
              {result.fabric_basis && <p className="mt-2 text-xs text-slate-500">Fabric basis: {result.fabric_basis}</p>}
            </div>
            <button onClick={exportExcel} disabled={busy} className="w-full px-3 py-2 border rounded text-sm bg-white disabled:opacity-60">Export costing sheet (Excel)</button>
            <details className="bg-white p-4 rounded-lg border text-sm"><summary className="cursor-pointer font-medium text-teal-700">Formulas</summary><ul className="mt-2 list-disc pl-5 text-xs text-slate-600 space-y-1">{result.formulas.map((x: string) => <li key={x}>{x}</li>)}</ul></details>
          </>)}
        </div>
      </div>
    </div>
  );
}
