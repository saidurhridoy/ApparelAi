"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

export default function Profile() {
  const { user, loading, setUser } = useAuth();
  const [form, setForm] = useState({ full_name: "", locale: "en" });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [org, setOrg] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);

  useEffect(() => {
    if (!user) return;
    setForm({ full_name: user.full_name || "", locale: user.locale || "en" });
    api("/api/users/organization").then(r => setOrg(r.organization)).catch(() => {});
    api("/api/users/organization/members").then(setMembers).catch(() => {});
  }, [user]);

  if (loading) return <div className="max-w-3xl mx-auto px-4 py-16 text-sm text-slate-500">Loading…</div>;
  if (!user) return <div className="max-w-xl mx-auto px-4 py-16 text-sm text-slate-600">Please <Link href="/login" className="text-teal-700 underline">login</Link>.</div>;

  const saveProfile = async (e: any) => {
    e.preventDefault();
    try {
      const updated = await api("/api/users/me", { method: "PUT", body: JSON.stringify(form) });
      setUser(updated); setMsg({ ok: true, text: "Profile updated." });
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); }
  };

  const changePassword = async (e: any) => {
    e.preventDefault();
    try {
      await api("/api/auth/change-password", { method: "POST", body: JSON.stringify(pw) });
      setPw({ current_password: "", new_password: "" }); setMsg({ ok: true, text: "Password changed." });
    } catch (e: any) { setMsg({ ok: false, text: String(e.message) }); }
  };

  return (
    <div className="max-w-3xl mx-auto px-4 py-8 space-y-5">
      <h1 className="text-2xl font-bold">Profile &amp; Settings</h1>
      {msg && <div className={`text-sm rounded p-3 border ${msg.ok ? "bg-teal-50 border-teal-200 text-teal-900" : "bg-red-50 border-red-200 text-red-800"}`}>{msg.text}</div>}

      <section className="bg-white border rounded-lg p-5 text-sm">
        <h2 className="font-semibold mb-3">Account</h2>
        <dl className="grid sm:grid-cols-2 gap-y-2">
          <dt className="text-slate-500">Email</dt><dd>{user.email}</dd>
          <dt className="text-slate-500">Role</dt><dd className="capitalize">{String(user.role).replace("_", " ")}</dd>
          <dt className="text-slate-500">Organization</dt><dd>{org ? `${org.name} (${org.type}, ${org.members} member${org.members === 1 ? "" : "s"})` : "Individual workspace"}</dd>
          <dt className="text-slate-500">Plan</dt><dd><Link href="/pricing" className="text-teal-700 underline">Manage plan</Link></dd>
        </dl>
      </section>

      <section className="bg-white border rounded-lg p-5 text-sm">
        <h2 className="font-semibold mb-3">Edit profile</h2>
        <form onSubmit={saveProfile} className="grid sm:grid-cols-2 gap-3">
          <label className="flex flex-col gap-1">Full name
            <input className="border p-2 rounded" value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1">Interface language
            <select className="border p-2 rounded" value={form.locale} onChange={e => setForm({ ...form, locale: e.target.value })}>
              <option value="en">English</option>
              <option value="bn">বাংলা (architecture ready)</option>
            </select>
          </label>
          <button className="sm:col-span-2 bg-teal-700 text-white py-2 rounded">Save profile</button>
        </form>
      </section>

      <section className="bg-white border rounded-lg p-5 text-sm">
        <h2 className="font-semibold mb-3">Change password</h2>
        <form onSubmit={changePassword} className="grid sm:grid-cols-2 gap-3">
          <input type="password" required className="border p-2 rounded" placeholder="Current password" value={pw.current_password} onChange={e => setPw({ ...pw, current_password: e.target.value })} />
          <input type="password" required minLength={8} className="border p-2 rounded" placeholder="New password (min 8 chars)" value={pw.new_password} onChange={e => setPw({ ...pw, new_password: e.target.value })} />
          <button className="sm:col-span-2 bg-slate-900 text-white py-2 rounded">Update password</button>
        </form>
      </section>

      {members.length > 1 && (
        <section className="bg-white border rounded-lg p-5 text-sm">
          <h2 className="font-semibold mb-3">Organization members</h2>
          <ul className="divide-y">
            {members.map(m => (
              <li key={m.id} className="py-2 flex justify-between"><span>{m.full_name || m.email}</span><span className="text-slate-500 capitalize">{m.role.replace("_", " ")}</span></li>
            ))}
          </ul>
          <p className="text-xs text-slate-500 mt-3">Inviting new members and managing their access is handled by your factory admin.</p>
        </section>
      )}

      <section className="bg-white border rounded-lg p-5 text-sm">
        <h2 className="font-semibold">AI configuration</h2>
        <p className="text-xs text-slate-600 mt-1 leading-relaxed">
          AI image reading runs in <strong>development mode</strong> unless an OpenAI API key is configured on the server.
          In development mode no garment details or measurements are inferred — you enter them yourself.
          Set <code className="bg-slate-100 px-1 rounded">OPENAI_API_KEY</code> in the backend environment to enable vision analysis.
        </p>
      </section>
    </div>
  );
}
