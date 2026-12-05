// All requests go to same-origin /api/* by default and are proxied to the backend
// by next.config.js rewrites. Set NEXT_PUBLIC_API_URL only if the API lives on a
// different public domain (e.g. api.example.com) and CORS is configured for it.
export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

export function getToken(): string | null {
  return typeof window !== "undefined" ? localStorage.getItem("token") : null;
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem("token", token);
  else localStorage.removeItem("token");
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Platform crash pages (FUNCTION_INVOCATION_FAILED, Next error HTML) are not
 *  something a merchandiser should ever be shown. Replace them with a plain,
 *  honest message; the real reason is in the server logs. */
function looksLikePlatformCrash(text: string): boolean {
  return /FUNCTION_INVOCATION_FAILED|FUNCTION_PAYLOAD_TOO_LARGE|An error occurred in the Server Components|<!DOCTYPE html/i.test(text || "");
}

function readDetail(text: string, fallback: string, status?: number): string {
  if (looksLikePlatformCrash(text)) {
    return "The server could not complete that request. Please try again — if it keeps happening, tell us via the feedback button and mention what you were doing.";
  }
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed?.detail === "string") {
      if (parsed.error_ref) return `${parsed.detail}`;
      return parsed.detail;
    }
    if (Array.isArray(parsed?.detail)) {
      return parsed.detail.map((d: any) => d.msg || JSON.stringify(d)).join("; ");
    }
    return fallback;
  } catch {
    const trimmed = (text || "").trim();
    if (!trimmed) return fallback;
    if (status === 500) {
      return "The server could not complete that request. Please try again — if it keeps happening, tell us via the feedback button and mention what you were doing.";
    }
    return trimmed.slice(0, 300);
  }
}

export async function api(path: string, opts: RequestInit & { raw?: boolean } = {}) {
  const token = getToken();
  const headers: Record<string, string> = { ...(opts.headers as any) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(opts.body instanceof FormData) && opts.body) headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_BASE}${path}`, { ...opts, headers });

  if (res.status === 401 && typeof window !== "undefined" && token) {
    localStorage.removeItem("token");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new ApiError(readDetail(text, res.statusText || `Request failed (${res.status})`, res.status), res.status);
  }
  if (res.status === 204) return null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

/** Download a generated document with the auth header applied. */
export async function downloadDocument(id: number | string, filename: string) {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/documents/${id}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new ApiError("Download failed", res.status);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
