"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useAuth } from "./AuthProvider";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/library", label: "Library" },
  { href: "/calculators/fabric", label: "Fabric Calc" },
  { href: "/calculators/costing", label: "Costing" },
  { href: "/documents", label: "Documents" },
  { href: "/pricing", label: "Pricing" },
];

export default function Navbar() {
  const { user, setUser } = useAuth();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const logout = () => { localStorage.removeItem("token"); setUser(null); window.location.href = "/"; };
  const link = (href: string, label: string) => (
    <Link
      key={href}
      href={href}
      onClick={() => setOpen(false)}
      className={`px-2 py-1 rounded ${pathname === href ? "text-teal-700 font-semibold" : "text-slate-600 hover:text-teal-700"}`}
    >
      {label}
    </Link>
  );
  return (
    <header className="bg-white border-b sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
        <Link href="/" className="font-bold text-lg text-teal-700 whitespace-nowrap">AI Merchandiser BD</Link>
        <nav className="hidden lg:flex items-center gap-1 text-sm">
          {user && LINKS.map(l => link(l.href, l.label))}
          {!user && link("/pricing", "Pricing")}
          {user?.role === "super_admin" && link("/admin", "Admin")}
          <a href="https://github.com/saidurhridoy/ApparelAi" target="_blank" rel="noreferrer" className="px-2 py-1 rounded text-slate-600 hover:text-teal-700">GitHub</a>
        </nav>
        <div className="flex items-center gap-2 text-sm">
          {user ? (
            <>
              <Link href="/profile" className="hidden sm:inline px-3 py-1.5 border rounded max-w-[180px] truncate">{user.email}</Link>
              <button onClick={logout} className="px-3 py-1.5 bg-slate-900 text-white rounded">Logout</button>
            </>
          ) : (
            <>
              <Link href="/login" className="px-3 py-1.5 border rounded">Login</Link>
              <Link href="/register" className="px-3 py-1.5 bg-teal-700 text-white rounded">Register</Link>
            </>
          )}
          <button onClick={() => setOpen(!open)} aria-label="Toggle menu" className="lg:hidden px-2 py-1.5 border rounded">☰</button>
        </div>
      </div>
      {open && (
        <nav className="lg:hidden border-t bg-white px-4 py-3 flex flex-col gap-2 text-sm">
          {(user ? LINKS : [{ href: "/pricing", label: "Pricing" }]).map(l => link(l.href, l.label))}
          {user?.role === "super_admin" && link("/admin", "Admin")}
          {user && link("/profile", "Profile & Settings")}
        </nav>
      )}
    </header>
  );
}
