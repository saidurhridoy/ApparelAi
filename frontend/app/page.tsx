import Link from "next/link";

const MODULES = [
  {
    title: "AI Tech Pack Generator",
    body: "Upload a sketch or reference photo. AI reads visible components — collar, placket, sleeves, pockets — then you confirm and complete the spec sheet yourself.",
    points: ["Measurement chart by size", "Bill of Materials", "Revision tracking", "PDF export"],
  },
  {
    title: "Fabric Consumption",
    body: "Knit weight method and woven marker-length method for polo, t-shirt, shirt and trouser — with GSM, width, marker efficiency and wastage.",
    points: ["Knit & woven workflows", "Per-size breakdown", "kg / m / yards / lbs", "Formula shown"],
  },
  {
    title: "Costing & FOB",
    body: "Deterministic engine covering fabric, trims, CM, print, embroidery, washing, packing, commercial, wastage and profit — in BDT and USD.",
    points: ["No AI-generated numbers", "Instant recalculation", "Excel export", "Full cost breakdown"],
  },
];

export default function Home() {
  return (
    <div>
      <section className="bg-gradient-to-b from-white to-slate-50 border-b">
        <div className="max-w-7xl mx-auto px-4 py-16 md:py-24 grid lg:grid-cols-2 gap-10 items-center">
          <div>
            <span className="inline-block text-xs font-semibold tracking-wide text-teal-700 bg-teal-50 border border-teal-200 rounded-full px-3 py-1">
              Built for Bangladesh garment industry
            </span>
            <h1 className="text-4xl md:text-5xl font-bold mt-5 leading-tight">
              Tech packs, consumption and FOB costing — in one workspace.
            </h1>
            <p className="mt-4 text-slate-600 text-lg">
              AI Merchandiser BD helps merchandisers, designers, factories and buying houses move from sketch to costing
              without spreadsheets. Transparent formulas, honest AI and exportable documents.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/register" className="px-6 py-3 bg-teal-700 hover:bg-teal-800 text-white rounded font-medium">Start free</Link>
              <Link href="/calculators/fabric" className="px-6 py-3 border rounded font-medium hover:bg-white">Try the calculators</Link>
            </div>
            <p className="text-xs text-slate-500 mt-3">Every plan is free · no card required · open source on <a href="https://github.com/saidurhridoy/ApparelAi" target="_blank" rel="noreferrer" className="text-teal-700 underline">GitHub</a></p>
          </div>
          <div className="bg-white border rounded-xl shadow-sm p-6">
            <div className="text-xs uppercase tracking-wide text-slate-500">Workflow</div>
            <ol className="mt-3 space-y-3 text-sm">
              {[
                ["1", "Create product", "Name the style, pick polo / t-shirt / shirt / trouser."],
                ["2", "Review AI reading", "AI lists visible components only — you confirm."],
                ["3", "Enter measurements", "Type the real values from your sample or spec sheet."],
                ["4", "Calculate", "Fabric consumption per size, then FOB in BDT / USD."],
                ["5", "Export", "Tech pack PDF, BOM Excel, measurement chart, costing sheet."],
              ].map(([n, t, d]) => (
                <li key={n} className="flex gap-3">
                  <span className="w-6 h-6 shrink-0 rounded-full bg-teal-700 text-white text-xs grid place-items-center">{n}</span>
                  <span><strong>{t}</strong><br /><span className="text-slate-600">{d}</span></span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-4 py-16">
        <h2 className="text-2xl font-bold">Four modules, one source of truth</h2>
        <p className="text-slate-600 mt-2 text-sm">Every specification and cost stays editable and traceable to the formula that produced it.</p>
        <div className="grid md:grid-cols-3 gap-5 mt-6">
          {MODULES.map(m => (
            <div key={m.title} className="bg-white border rounded-lg p-5 shadow-sm flex flex-col">
              <h3 className="font-semibold">{m.title}</h3>
              <p className="text-sm text-slate-600 mt-2">{m.body}</p>
              <ul className="mt-3 text-xs text-slate-500 space-y-1">
                {m.points.map(p => <li key={p}>• {p}</li>)}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-slate-900 text-white">
        <div className="max-w-7xl mx-auto px-4 py-14 grid md:grid-cols-3 gap-8">
          <div>
            <h3 className="font-semibold">No invented numbers</h3>
            <p className="text-sm text-slate-300 mt-2">Fabric and costing run on documented textile formulas and print their inputs. AI only interprets what the image shows.</p>
          </div>
          <div>
            <h3 className="font-semibold">Organization isolation</h3>
            <p className="text-sm text-slate-300 mt-2">Factories and buying houses get separate workspaces. Private documents never cross organizations.</p>
          </div>
          <div>
            <h3 className="font-semibold">Honest AI status</h3>
            <p className="text-sm text-slate-300 mt-2">Without an API key the app tells you it is in development mode instead of faking results.</p>
          </div>
        </div>
      </section>

      <section className="border-t bg-teal-50/60">
        <div className="max-w-7xl mx-auto px-4 py-12 grid md:grid-cols-2 gap-8 items-center">
          <div>
            <h2 className="text-xl font-bold">Have an idea, found a bug, or want a feature?</h2>
            <p className="text-sm text-slate-600 mt-2">
              Tell us right now — no account, no email chain. Use the <strong>Feedback</strong> button in the
              corner of any screen; it goes straight to the maintainer. Signed-in users get a reply by email if
              they leave one.
            </p>
          </div>
          <div className="text-sm text-slate-600 md:border-l md:pl-8">
            <p className="font-medium text-slate-900">What we read most carefully</p>
            <ul className="mt-2 space-y-1">
              <li>• A consumption figure that differs from your actual marker</li>
              <li>• A costing input you need that we do not have</li>
              <li>• A garment type or sizing table you use daily</li>
              <li>• Anything that felt slow, confusing or broken</li>
            </ul>
          </div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-4 py-16 text-center">
        <h2 className="text-2xl font-bold">Ready to replace your fabric spreadsheets?</h2>
        <p className="text-sm text-slate-600 mt-2">All plans are free — no payment is taken anywhere in the app.</p>
        <div className="mt-5 flex justify-center gap-3">
          <Link href="/register" className="px-6 py-3 bg-teal-700 text-white rounded font-medium">Create free account</Link>
          <Link href="/pricing" className="px-6 py-3 border rounded font-medium">See plans (all free)</Link>
        </div>
      </section>
    </div>
  );
}
