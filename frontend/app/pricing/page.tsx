"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

type Plan = { id: string; name: string; price_bdt: number | null };

const FEATURES: Record<string, string[]> = {
  free: ["1 user", "5 products", "Fabric & costing calculators", "PDF/Excel export"],
  starter: ["1 user", "25 products", "All calculators", "Document library"],
  professional: ["2 users", "Unlimited products", "Revision history", "Priority support"],
  pro: ["5 users", "Unlimited products", "Advanced exports", "Priority support"],
  factory: ["Up to 25 users", "Org workspace", "Org document isolation", "Admin dashboard"],
  buying_house: ["Up to 50 users", "Multi-team workspace", "Buyer-ready tech packs", "Dedicated onboarding"],
  enterprise: ["Unlimited users", "Custom SLAs", "Custom integrations", "Dedicated support"],
};

export default function Pricing() {
  const { user } = useAuth();
  const [plans, setPlans] = useState<Plan[]>([]);
  const [current, setCurrent] = useState<string>("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api("/api/users/plans").then(setPlans).catch(() => {});
    if (user) api("/api/users/subscription/me").then(r => setCurrent(r.plan)).catch(() => {});
  }, [user]);

  const choose = async (p: string) => {
    if (!user) { window.location.href = "/register"; return; }
    const r = await api("/api/users/subscription/change", { method: "POST", body: JSON.stringify({ plan: p }) });
    setCurrent(p);
    setNotice(r.note || "Plan recorded.");
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-10">
      <h1 className="text-2xl font-bold">Plans &amp; pricing</h1>
      <p className="text-sm text-slate-600 mt-1 max-w-2xl">
        BDT pricing built for the local industry. <strong>Billing is not activated</strong> until a payment gateway
        (e.g. SSLCommerz / bKash) is connected and business authorisation is confirmed — selecting a plan records your
        choice only.
      </p>
      {notice && <div className="mt-4 text-sm bg-teal-50 border border-teal-200 text-teal-900 rounded p-3">{notice}</div>}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-6">
        {plans.map(p => (
          <div key={p.id} className={`bg-white border rounded-lg p-5 shadow-sm flex flex-col ${current === p.id ? "border-teal-600 ring-1 ring-teal-600" : ""}`}>
            <h2 className="font-semibold">{p.name}</h2>
            <p className="text-2xl font-bold mt-1">{p.price_bdt === null ? "Custom" : `৳${p.price_bdt.toLocaleString()}`}<span className="text-sm font-normal text-slate-500">{p.price_bdt === null ? "" : "/month"}</span></p>
            <ul className="text-xs text-slate-600 mt-3 space-y-1 flex-1">
              {(FEATURES[p.id] || []).map(f => <li key={f}>• {f}</li>)}
            </ul>
            <button onClick={() => choose(p.id)} className={`mt-4 py-2 rounded text-sm font-medium ${current === p.id ? "bg-slate-200 text-slate-700" : "bg-teal-700 text-white hover:bg-teal-800"}`}>
              {current === p.id ? "Current plan" : "Select plan"}
            </button>
          </div>
        ))}
        {plans.length === 0 && <p className="text-sm text-slate-500">Loading plans…</p>}
      </div>

      <div className="bg-white border rounded-lg p-5 mt-8 text-sm">
        <h2 className="font-semibold">What happens next</h2>
        <ul className="mt-2 text-slate-600 space-y-1 text-xs">
          <li>• Plan selection is stored against your account for the current session and future billing.</li>
          <li>• No card details are collected and no charges are made in this version.</li>
          <li>• Once a gateway is connected, upgrade/downgrade will run through normal subscription flow with invoices.</li>
        </ul>
        {!user && <p className="mt-3 text-sm"><Link href="/register" className="text-teal-700 underline">Create a free account</Link> to keep your plan choice.</p>}
      </div>
    </div>
  );
}
