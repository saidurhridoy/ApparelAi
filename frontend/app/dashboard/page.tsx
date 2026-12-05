"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function Dashboard() {
  const { user, loading } = useAuth();
  const [products, setProducts] = useState<any[] | null>(null);
  const [docs, setDocs] = useState<any[]>([]);
  const [sub, setSub] = useState<any>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!user) return;
    api("/api/products").then(setProducts).catch((e: any) => { setProducts([]); setErr(String(e.message)); });
    api("/api/documents").then(setDocs).catch(() => {});
    api("/api/users/subscription/me").then(setSub).catch(() => {});
  }, [user]);

  if (loading) return <div className="max-w-7xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user) return (
    <div className="max-w-xl mx-auto px-4 py-16 text-center">
      <h1 className="text-2xl font-bold">Sign in to open your dashboard</h1>
      <div className="mt-4 flex justify-center gap-3">
        <Link href="/login" className="px-4 py-2 bg-teal-700 text-white rounded">Login</Link>
        <Link href="/register" className="px-4 py-2 border rounded">Create free account</Link>
      </div>
    </div>
  );

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="text-sm text-slate-600">Welcome{user.full_name ? `, ${user.full_name}` : ""} · {user.role.replace("_", " ")}</p>
        </div>
        <Link href="/products/new" className="px-4 py-2 bg-teal-700 text-white rounded text-sm">+ New product</Link>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-6">
        {[
          ["Products", products === null ? "—" : products.length, "/library"],
          ["Documents", docs.length, "/documents"],
          ["Plan", sub?.plan ?? "free", "/pricing"],
          ["Project", "GitHub", "https://github.com/saidurhridoy/ApparelAi"],
        ].map(([label, value, href]: any) => (
          <Link key={label} href={href} className="bg-white p-4 rounded-lg border shadow-sm hover:border-teal-500" target={label === "Project" ? "_blank" : undefined} rel={label === "Project" ? "noreferrer" : undefined}>
            <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
            <div className="text-xl font-semibold mt-1 capitalize">{String(value)}</div>
          </Link>
        ))}
      </div>

      <div className="grid lg:grid-cols-3 gap-4 mt-6">
        <div className="lg:col-span-2 bg-white rounded-lg border shadow-sm p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">Recent products</h2>
            <Link href="/library" className="text-sm text-teal-700 underline">View all</Link>
          </div>
          {err && <p className="text-xs text-red-600 mt-2">{err}</p>}
          {products?.length === 0 && <p className="text-sm text-slate-500 mt-3">No products yet — create your first tech pack.</p>}
          <ul className="mt-3 divide-y">
            {products?.slice(0, 6).map(p => (
              <li key={p.id} className="py-2.5 flex items-center justify-between gap-2 text-sm">
                <span className="truncate"><span className="font-medium">{p.name}</span> <span className="text-slate-500 capitalize">· {p.garment_type}</span></span>
                <span className="flex items-center gap-3 whitespace-nowrap">
                  <span className="text-xs text-slate-500">Rev {p.revision} · {p.status}</span>
                  <Link href={`/techpack?id=${p.id}`} className="text-teal-700 underline">Open</Link>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <div className="bg-white rounded-lg border shadow-sm p-5">
          <h2 className="font-semibold">Quick actions</h2>
          <div className="mt-3 flex flex-col gap-2 text-sm">
            <Link href="/products/new" className="px-3 py-2 border rounded hover:bg-slate-50">Create product &amp; tech pack</Link>
            <Link href="/calculators/fabric" className="px-3 py-2 border rounded hover:bg-slate-50">Fabric consumption</Link>
            <Link href="/calculators/costing" className="px-3 py-2 border rounded hover:bg-slate-50">Costing &amp; FOB</Link>
            <Link href="/documents" className="px-3 py-2 border rounded hover:bg-slate-50">Document library</Link>
            <Link href="/pricing" className="px-3 py-2 border rounded hover:bg-slate-50">Plan &amp; billing</Link>
          </div>
          <p className="text-xs text-slate-500 mt-4 leading-relaxed">Fabric and costing figures come from a deterministic engine. AI only reads visible garment components from your sketch — you confirm every measurement.</p>
        </div>
      </div>
    </div>
  );
}
