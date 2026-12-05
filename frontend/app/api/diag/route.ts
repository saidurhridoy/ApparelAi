// End-to-end smoke test for the deployed web app, gated behind DIAGNOSTIC_KEY.
//
// Why this exists: the browser->web->API hop is the part that produced an opaque
// platform crash page, and it is the one piece that cannot be exercised from a
// plain GET or from outside the deployment. This route runs the real thing -
// register, login, POST /api/products through the public origin (i.e. through
// app/api/[...path]/route.ts), read it back, then delete it - and reports each
// step as JSON. It answers "Not found" unless DIAGNOSTIC_KEY is set and matches, and it always
// tries to clean up the product it created.
//
// GET /api/diag?key=<DIAGNOSTIC_KEY>

import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Step = { step: string; ok: boolean; status?: number; detail?: string };

// Always answers 200: the HTTP status of a diagnostic must not decide whether the
// diagnosis can be read. `ok` in the body is the verdict; each step carries the
// real upstream status and timing.
const json = (body: unknown) =>
  Response.json(body, { status: 200, headers: { "cache-control": "no-store" } });

export async function GET(req: NextRequest) {
  const expected = process.env.DIAGNOSTIC_KEY;
  if (!expected || req.nextUrl.searchParams.get("key") !== expected) {
    return json({ ok: false, error: "Not found" });
  }

  // Talk to ourselves over the public origin so the request goes down exactly the
  // path a browser uses (edge -> Next route handler -> API).
  const origin = process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : req.nextUrl.origin;

  const steps: Step[] = [];
  const email = `smoke+${Math.random().toString(36).slice(2, 10)}@example.com`;
  let token = "";
  let productId: number | null = null;

  async function call(path: string, init: RequestInit = {}) {
    const started = Date.now();
    const res = await fetch(`${origin}${path}`, {
      ...init,
      cache: "no-store",
      headers: { "content-type": "application/json", ...(init.headers as any) },
      signal: AbortSignal.timeout(30_000),
    });
    const text = await res.text();
    return { res, text, ms: Date.now() - started };
  }

  try {
    // 1. An unauthenticated write must come back as JSON 401, not a crash page.
    {
      const { res, text, ms } = await call("/api/products", {
        method: "POST",
        body: JSON.stringify({ name: "should not be created" }),
      });
      const isJson = text.trim().startsWith("{");
      steps.push({
        step: "unauthenticated_post_returns_json_401",
        ok: res.status === 401 && isJson,
        status: res.status,
        detail: `${ms}ms ${text.slice(0, 160)}`,
      });
    }

    // 2. Register a throwaway user (409 means it already exists - create it fresh).
    {
      const { res, text, ms } = await call("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password: "SmokeTest123!", full_name: "Smoke Test" }),
      });
      steps.push({
        step: "register",
        ok: res.status === 201 || res.status === 200,
        status: res.status,
        detail: `${ms}ms ${text.slice(0, 160)}`,
      });
      if (!(res.status === 201 || res.status === 200)) throw new Error("register failed");
    }

    // 3. Login.
    {
      const { res, text, ms } = await call("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password: "SmokeTest123!" }),
      });
      const parsed = safeJson(text);
      token = parsed?.access_token || "";
      steps.push({
        step: "login",
        ok: res.status === 200 && !!token,
        status: res.status,
        detail: `${ms}ms token=${token ? "yes" : "no"}`,
      });
      if (!token) throw new Error("login failed");
    }

    // 4. Create a product exactly as /products/new does.
    {
      const { res, text, ms } = await call("/api/products", {
        method: "POST",
        headers: { authorization: `Bearer ${token}` },
        body: JSON.stringify({
          name: "Smoke test polo",
          garment_type: "polo",
          description: "Created by /api/diag",
        }),
      });
      const parsed = safeJson(text);
      productId = typeof parsed?.id === "number" ? parsed.id : null;
      steps.push({
        step: "create_product",
        ok: res.status === 201 && productId !== null,
        status: res.status,
        detail: `${ms}ms id=${productId} ${productId ? "" : text.slice(0, 200)}`,
      });
      if (productId === null) throw new Error("create product failed");
    }

    // 5. Read it back (what /techpack?id= does on load).
    {
      const { res, ms } = await call(`/api/products/${productId}`, {
        headers: { authorization: `Bearer ${token}` },
      });
      steps.push({ step: "get_product", ok: res.status === 200, status: res.status, detail: `${ms}ms` });
    }

    return json({ ok: steps.every((s) => s.ok), origin, email, steps });
  } catch (error: any) {
    return json({
      ok: false,
      origin,
      email,
      steps,
      error: `${error?.name || "Error"}: ${String(error?.message || error).slice(0, 300)}`,
    });
  } finally {
    // Never leave test data behind: the product goes, the throwaway account is
    // inert without its password being known by anyone.
    if (productId !== null && token) {
      try {
        await call(`/api/products/${productId}`, {
          method: "DELETE",
          headers: { authorization: `Bearer ${token}` },
        });
      } catch {
        /* best effort */
      }
    }
  }
}

function safeJson(text: string): any {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}
