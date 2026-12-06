"use client";
// "Draft this pack with AI" panel.
//
// The flow is deliberately a review step, not a magic button:
//   1. optional design photo + a written brief
//   2. Gemini returns a *proposal* (never saved by the model)
//   3. the merchandiser reads what it wrote, then either discards it or confirms it
//      - confirming stamps provenance and only then does the PDF describe the garment
//      from the AI reading instead of the generic family callouts.
// Measurements are never part of the proposal; that chart stays human.

import { useRef, useState } from "react";
import { api } from "@/lib/api";

type Draft = {
  state: "draft" | "unavailable";
  model?: string;
  reason?: string;
  error?: string;
  detail?: string;
  confidence?: number;
  warning?: string;
  garment_type?: string | null;
  summary?: Record<string, any>;
  design_signatures?: { detail: string; specification: string }[];
  colorways?: any[];
  materials?: any[];
  sewing?: { operations?: any[] };
  cutting?: { operations?: any[] };
  cannot_determine?: string[];
  has_image?: boolean;
  techpack?: any;
  materials_plan?: any;
};

export function AiDraftPanel({
  productId,
  garmentType,
  quantity,
  onConfirmed,
  onNotice,
}: {
  productId: string;
  garmentType?: string;
  quantity?: number;
  onConfirmed: (payload: any) => void;
  onNotice: (n: { ok: boolean; text: string }) => void;
}) {
  const [open, setOpen] = useState(false);
  const [brief, setBrief] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const run = async () => {
    setBusy(true);
    setDraft(null);
    onNotice({ ok: true, text: "Asking Gemini for a draft — a full pack can take up to a minute." });
    try {
      const fd = new FormData();
      fd.append("brief", brief);
      // the order quantity already in the pack drives every gross-up, so draft against it
      fd.append("quantity", String(quantity && quantity > 0 ? quantity : 1000));
      if (file) fd.append("file", file);
      const r: Draft = await api(`/api/products/${productId}/techpack/ai-draft`, {
        method: "POST",
        body: fd,
      });
      setDraft(r);
      onNotice(
        r.state === "draft"
          ? { ok: true, text: "Draft ready. Read it, then confirm or discard." }
          : { ok: false, text: r.reason || r.error || "AI drafting is unavailable." },
      );
    } catch (e: any) {
      onNotice({ ok: false, text: String(e.message || e) });
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    if (!draft?.techpack) return;
    setBusy(true);
    try {
      const r = await api(`/api/products/${productId}/techpack/ai-draft/confirm`, {
        method: "POST",
        body: JSON.stringify({ techpack: draft.techpack }),
      });
      onConfirmed(r);
      setDraft(null);
      setFile(null);
      setBrief("");
      if (fileRef.current) fileRef.current.value = "";
      onNotice({ ok: true, text: "AI draft saved and marked as confirmed. Edit anything, then export." });
    } catch (e: any) {
      onNotice({ ok: false, text: String(e.message || e) });
    } finally {
      setBusy(false);
    }
  };

  const unavailable = draft?.state === "unavailable";

  return (
    <section className="bg-white rounded-lg border shadow-sm">
      <header className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
        <div>
          <h3 className="font-semibold text-sm">Draft the whole pack with AI</h3>
          <p className="text-xs text-slate-500">
            Gemini reads the design photo and your brief, then proposes construction, BOM, cutting and
            sewing for this order quantity ({quantity ? quantity.toLocaleString() : "1,000"} pcs). It never
            drafts measurements — that chart is yours.
          </p>
        </div>
        <button onClick={() => setOpen((v) => !v)} className="px-3 py-1.5 border rounded text-sm">
          {open ? "Hide" : "Open AI drafting"}
        </button>
      </header>

      {open && (
        <div className="px-5 pb-5 space-y-3 text-sm border-t pt-4">
          <label className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">Style brief (buyer, fabric, silhouette, finish…)</span>
            <textarea
              rows={4}
              className="border p-2 rounded"
              placeholder="e.g. Men's relaxed overshirt, 100% cotton poplin 120 gsm, camp collar, two patch pockets, garment wash, SS26, 1500 pcs."
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">Design reference (optional — JPG/PNG/WEBP, ≤10 MB)</span>
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="text-xs"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={run}
              disabled={busy || (!brief.trim() && !file)}
              className="px-3 py-1.5 bg-teal-700 text-white rounded disabled:opacity-40"
            >
              {busy ? "Drafting…" : "Draft pack"}
            </button>
            {draft && (
              <button onClick={() => setDraft(null)} disabled={busy} className="px-3 py-1.5 border rounded">
                Discard draft
              </button>
            )}
          </div>

          {unavailable && (
            <div className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <p className="font-medium">{draft?.error || "AI drafting is unavailable."}</p>
              <p className="mt-1">{draft?.reason}</p>
              {draft?.detail && <p className="mt-1 text-amber-800">{draft.detail}</p>}
              <p className="mt-2">
                Nothing was written. Load the starter template and edit it by hand, or fix the key and try
                again.
              </p>
            </div>
          )}

          {draft?.state === "draft" && (
            <div className="rounded border p-3 space-y-2">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="px-2 py-0.5 rounded bg-teal-700 text-white font-medium">
                  AI draft · unconfirmed
                </span>
                <span className="text-slate-500">{draft.model}</span>
                <span className="text-slate-500">
                  confidence {Math.round((draft.confidence || 0) * 100)}%
                </span>
                <span className="text-slate-500">{draft.has_image ? "read from photo + brief" : "brief only"}</span>
              </div>
              {draft.warning && (
                <p className="text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded p-2">
                  {draft.warning}
                </p>
              )}
              <div className="grid sm:grid-cols-2 gap-2 text-xs">
                <ul className="space-y-0.5 list-disc pl-4">
                  <li>
                    Garment: <strong>{draft.garment_type || "not stated"}</strong>
                  </li>
                  <li>
                    Materials: <strong>{draft.materials?.length || 0}</strong> lines
                  </li>
                  <li>
                    Sewing ops: <strong>{draft.sewing?.operations?.length || 0}</strong>
                  </li>
                  <li>
                    Cutting ops: <strong>{draft.cutting?.operations?.length || 0}</strong>
                  </li>
                </ul>
                <ul className="space-y-0.5 list-disc pl-4">
                  <li>
                    Colourways: <strong>{draft.colorways?.length || 0}</strong>
                  </li>
                  <li>
                    Design points: <strong>{draft.design_signatures?.length || 0}</strong>
                  </li>
                  <li>
                    Order qty used: <strong>{draft.materials_plan?.quantity?.toLocaleString() || "—"}</strong> pcs
                  </li>
                  <li>
                    Material cost: <strong>
                      ${Number(draft.materials_plan?.material_cost_total_usd || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </strong>{" "}
                    (no prices entered yet)
                  </li>
                </ul>
              </div>
              {!!draft.cannot_determine?.length && (
                <p className="text-xs text-slate-600">
                  Cannot be determined from what it was given: {draft.cannot_determine.join(", ")}.
                </p>
              )}
              {!!draft.design_signatures?.length && (
                <details className="text-xs">
                  <summary className="cursor-pointer text-slate-600">
                    Read the {draft.design_signatures.length} design points it found
                  </summary>
                  <table className="w-full mt-2">
                    <tbody>
                      {draft.design_signatures.map((d, i) => (
                        <tr key={i} className="border-b align-top">
                          <td className="py-1 pr-2 font-medium whitespace-nowrap">{d.detail}</td>
                          <td className="py-1 text-slate-600">{d.specification}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              )}
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  onClick={confirm}
                  disabled={busy}
                  className="px-3 py-1.5 bg-slate-800 text-white rounded disabled:opacity-40"
                >
                  Use this draft
                </button>
                <span className="text-xs text-slate-500 self-center">
                  Replaces the current pack and marks it confirmed. The measurement chart is untouched.
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
