"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

type Plan = { id: string; name: string; price_bdt: number; price_label?: string };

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
        Every plan is <strong>Free</strong> right now. We are not taking payments — no card details, no charges and no
        invoices. Plans only describe how much workspace each tier is designed for; you can pick any of them at no cost.
      </p>
      {notice && <div className="mt-4 text-sm bg-teal-50 border border-teal-200 text-teal-900 rounded p-3">{notice}</div>}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-6">
        {plans.map(p => (
          <div key={p.id} className={`bg-white border rounded-lg p-5 shadow-sm flex flex-col ${current === p.id ? "border-teal-600 ring-1 ring-teal-600" : ""}`}>
            <div className="flex items-baseline gap-2">
              <h2 className="font-semibold">{p.name}</h2>
              <span className="text-[11px] font-semibold uppercase tracking-wide text-teal-700 bg-teal-50 border border-teal-200 rounded-full px-2 py-0.5">Free</span>
            </div>
            <p className="text-2xl font-bold mt-1 text-teal-700">Free</p>
            <p className="text-xs text-slate-500">no payment · no card required</p>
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
          <li>• Every plan costs nothing today and your choice is simply recorded on your account.</li>
          <li>• No card details are collected, no charges are made and no invoices are issued.</li>
          <li>• If paid tiers are introduced later, you will be told before anything changes and nothing will be charged automatically.</li>
        </ul>
        {!user && <p className="mt-3 text-sm"><Link href="/register" className="text-teal-700 underline">Create a free account</Link> to keep your plan choice.</p>}
        <p className="mt-3 text-xs text-slate-500">Source code and project home: <a href="https://github.com/saidurhridoy/ApparelAi" target="_blank" rel="noreferrer" className="text-teal-700 underline">github.com/saidurhridoy/ApparelAi</a></p>
      </div>
    </div>
  );
}
