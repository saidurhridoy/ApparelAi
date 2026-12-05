"use client";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";

const CATEGORIES = [
  { id: "general", label: "General" },
  { id: "idea", label: "Idea" },
  { id: "bug", label: "Something broke" },
  { id: "pricing", label: "Plans" },
  { id: "praise", label: "Praise" },
  { id: "complaint", label: "Complaint" },
];

export default function FeedbackWidget() {
  const pathname = usePathname();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");
  const [form, setForm] = useState({
    category: "general",
    rating: 0,
    message: "",
    name: "",
    contact: "",
    website: "", // honeypot
  });

  const reset = () => {
    setForm({ category: "general", rating: 0, message: "", name: "", contact: "", website: "" });
    setErr("");
    setSent(false);
    setBusy(false);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api("/api/feedback", {
        method: "POST",
        body: JSON.stringify({
          category: form.category,
          rating: form.rating || null,
          message: form.message,
          name: form.name || null,
          contact: form.contact || null,
          page: pathname,
          website: form.website,
        }),
      });
      setSent(true);
      setForm({ ...form, message: "" });
    } catch (e: any) {
      setErr(String(e.message || "Could not send feedback."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {/* Launcher */}
      <button
        type="button"
        onClick={() => { setOpen(!open); if (!open) setErr(""); }}
        aria-expanded={open}
        aria-label="Share feedback"
        className="no-print fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 rounded-full bg-teal-700 px-4 py-3 text-sm font-medium text-white shadow-lg hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-400 focus:ring-offset-2"
      >
        <span aria-hidden>💬</span>
        <span className="hidden sm:inline">{open ? "Close" : "Feedback"}</span>
      </button>

      {open && (
        <div className="no-print fixed bottom-20 right-4 left-4 sm:left-auto sm:w-[380px] z-40">
          <div className="card p-4 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-semibold text-sm">Share feedback instantly</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  No account needed. Tell us what works, what is broken or what you want next.
                </p>
              </div>
              <button onClick={() => { setOpen(false); reset(); }} aria-label="Close feedback form" className="text-slate-400 hover:text-slate-700 text-lg leading-none">×</button>
            </div>

            {sent ? (
              <div className="mt-4">
                <div className="bg-teal-50 border border-teal-200 text-teal-900 rounded p-3 text-sm">
                  Thank you — your feedback reached us and will be read.
                </div>
                <div className="mt-3 flex gap-2">
                  <button onClick={reset} className="btn-outline flex-1">Send another</button>
                  <button onClick={() => { setOpen(false); reset(); }} className="btn-primary flex-1">Done</button>
                </div>
              </div>
            ) : (
              <form onSubmit={submit} className="mt-3 space-y-3 text-sm">
                <div className="flex flex-wrap gap-1.5">
                  {CATEGORIES.map(c => (
                    <button
                      type="button"
                      key={c.id}
                      onClick={() => setForm({ ...form, category: c.id })}
                      className={`px-2.5 py-1 rounded-full border text-xs ${form.category === c.id ? "bg-teal-700 border-teal-700 text-white" : "bg-white border-slate-300 text-slate-600 hover:border-teal-500"}`}
                    >
                      {c.label}
                    </button>
                  ))}
                </div>

                <label className="flex flex-col gap-1">
                  <span className="text-xs text-slate-500">Your message *</span>
                  <textarea
                    required
                    minLength={3}
                    maxLength={2000}
                    rows={4}
                    className="input resize-y"
                    placeholder="e.g. The fabric calculator gave a different figure than our marker — here is my input…"
                    value={form.message}
                    onChange={e => setForm({ ...form, message: e.target.value })}
                  />
                  <span className="text-[11px] text-slate-400 self-end">{form.message.length}/2000</span>
                </label>

                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500">Rate us (optional)</span>
                  {[1, 2, 3, 4, 5].map(n => (
                    <button
                      type="button"
                      key={n}
                      onClick={() => setForm({ ...form, rating: form.rating === n ? 0 : n })}
                      aria-label={`${n} star${n > 1 ? "s" : ""}`}
                      className={`text-lg leading-none ${n <= form.rating ? "text-amber-500" : "text-slate-300 hover:text-amber-400"}`}
                    >
                      ★
                    </button>
                  ))}
                </div>

                {!user && (
                  <div className="grid grid-cols-2 gap-2">
                    <label className="flex flex-col gap-1">
                      <span className="text-xs text-slate-500">Name (optional)</span>
                      <input className="input" maxLength={80} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
                    </label>
                    <label className="flex flex-col gap-1">
                      <span className="text-xs text-slate-500">Email for a reply (optional)</span>
                      <input type="email" className="input" maxLength={120} value={form.contact} onChange={e => setForm({ ...form, contact: e.target.value })} />
                    </label>
                  </div>
                )}

                {/* Honeypot — hidden from real users */}
                <input
                  type="text"
                  tabIndex={-1}
                  autoComplete="off"
                  aria-hidden="true"
                  className="hidden"
                  value={form.website}
                  onChange={e => setForm({ ...form, website: e.target.value })}
                />

                {err && <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded p-2 break-words">{err}</p>}

                <button disabled={busy} className="btn-primary w-full">
                  {busy ? "Sending…" : "Send feedback"}
                </button>
                <p className="text-[11px] text-slate-400">
                  We only store what you type here — no tracking, no cookies. Seen on: {pathname}
                </p>
              </form>
            )}
          </div>
        </div>
      )}
    </>
  );
}
