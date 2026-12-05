"use client";
import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

const Ctx = createContext<any>({ user: null, setUser: () => {}, loading: true });

export function AuthProvider({ children }: any) {
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const t = typeof window !== "undefined" ? localStorage.getItem("token") : null;
    if (!t) { setLoading(false); return; }
    api("/api/auth/me")
      .then(setUser)
      .catch(() => localStorage.removeItem("token"))
      .finally(() => setLoading(false));
  }, []);
  return <Ctx.Provider value={{ user, setUser, loading }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
