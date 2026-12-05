"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function Admin() {
  const { user, loading } = useAuth();
  const [stats, setStats] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [orgs, setOrgs] = useState<any[]>([]);
  const [err, setErr] = useState("");

  const load = () => {
    api("/api/admin/stats").then(setStats).catch((e: any) => setErr(String(e.message)));
    api("/api/admin/users").then(setUsers).catch(() => {});
    api("/api/admin/audit").then(setAudit).catch(() => {});
    api("/api/admin/organizations").then(setOrgs).catch(() => {});
  };
  useEffect(() => { if (user?.role === "super_admin") load(); }, [user]);

  const setRole = async (id: number, role: string) => { await api(`/api/admin/users/${id}/role`, { method: "PUT", body: JSON.stringify({ role }) }); load(); };
  const toggleActive = async (u: any) => { await api(`/api/admin/users/${u.id}/active`, { method: "PUT", body: JSON.stringify({ is_active: !u.is_active }) }); load(); };

  if (loading) return <div className="max-w-6xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user || user.role !== "super_admin") return (
    <div className="max-w-xl mx-auto px-4 py-16 text-sm text-slate-600">
      Admin area is restricted to super administrators. <Link href="/dashboard" className="text-teal-700 underline">Back to dashboard</Link>
    </div>
  );

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      <h1 className="text-2xl font-bold">Admin Dashboard</h1>
      <p className="text-sm text-slate-600">Platform-wide monitoring, user administration and audit trail.</p>
      <div className="mt-3 flex flex-wrap gap-2 text-sm">
        <Link href="/admin/feedback" className="px-3 py-1.5 bg-teal-700 text-white rounded">Feedback inbox →</Link>
      </div>
      {err && <p className="text-sm text-red-600 mt-3">{err}</p>}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-6">
        {stats && Object.entries(stats).map(([k, v]) => (
          <div key={k} className="bg-white border rounded-lg p-4">
            <div className="text-xs uppercase tracking-wide text-slate-500">{k}</div>
            <div className="text-2xl font-semibold mt-1">{String(v)}</div>
          </div>
        ))}
      </div>

      <section className="bg-white border rounded-lg mt-6 overflow-x-auto">
        <h2 className="font-semibold p-4 border-b">Users ({users.length})</h2>
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500 bg-slate-50"><tr><th className="p-3">Email</th><th>Role</th><th>Org</th><th>Status</th><th className="p-3">Actions</th></tr></thead>
          <tbody>
            {users.map(u => (
              <tr key={u.id} className="border-t">
                <td className="p-3">{u.email}</td>
                <td>
                  <select className="border rounded p-1 text-xs" value={u.role} onChange={e => setRole(u.id, e.target.value)}>
                    {["individual", "factory_admin", "merchandiser", "designer", "team_member", "super_admin"].map(r => <option key={r} value={r}>{r}</option>)}
                  </select>
                </td>
                <td>{u.organization_id ? `#${u.organization_id}` : "—"}</td>
                <td>{u.is_active ? <span className="text-teal-700">active</span> : <span className="text-red-600">disabled</span>}</td>
                <td className="p-3"><button onClick={() => toggleActive(u)} className="underline text-xs">{u.is_active ? "Disable" : "Enable"}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <div className="grid lg:grid-cols-2 gap-4 mt-6">
        <section className="bg-white border rounded-lg p-4">
          <h2 className="font-semibold mb-2">Organizations ({orgs.length})</h2>
          <ul className="divide-y text-sm">
            {orgs.map(o => <li key={o.id} className="py-2 flex justify-between"><span>{o.name}</span><span className="text-slate-500 capitalize">{o.type}</span></li>)}
            {orgs.length === 0 && <li className="py-2 text-slate-500 text-sm">No organizations yet.</li>}
          </ul>
        </section>
        <section className="bg-white border rounded-lg p-4">
          <h2 className="font-semibold mb-2">Audit log (latest 100)</h2>
          <ul className="divide-y text-xs max-h-80 overflow-auto">
            {audit.map(a => (
              <li key={a.id} className="py-1.5 flex justify-between gap-2">
                <span><strong>{a.action}</strong> {a.details ? `— ${a.details}` : ""}</span>
                <span className="text-slate-400 whitespace-nowrap">{a.created_at}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
