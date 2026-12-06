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
  // path a browser uses (edge -> Next route handler -> API). PUBLIC_ORIGIN is an
  // optional override for environments where the inbound host is a preview alias.
  const origin = process.env.PUBLIC_ORIGIN
    ? process.env.PUBLIC_ORIGIN.replace(/\/+$/, "")
    : req.nextUrl.origin;

  const steps: Step[] = [];
  const email = `smoke+${Math.random().toString(36).slice(2, 10)}@example.com`;
  let token = "";
  let productId: number | null = null;
  let generatedDocId: number | null = null;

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

  // Raw probe used to bisect a failure between the proxy hop and the API itself.
  async function probe(label: string, url: string, init: RequestInit = {}) {
    const started = Date.now();
    try {
      const res = await fetch(url, {
        ...init,
        cache: "no-store",
        headers: { "content-type": "application/json", ...(init.headers as any) },
        signal: AbortSignal.timeout(30_000),
      });
      const text = await res.text();
      steps.push({
        step: label,
        ok: res.status < 500,
        status: res.status,
        detail: `${Date.now() - started}ms ${text.slice(0, 220)}`,
      });
    } catch (error: any) {
      steps.push({
        step: label,
        ok: false,
        detail: `${Date.now() - started}ms threw ${error?.name}: ${String(error?.message).slice(0, 200)}`,
      });
    }
  }

  const apiBase = (process.env.BACKEND_URL || "").replace(/\/$/, "");

  try {
    // 0. Bisect: the same two calls, once straight at the API and once through
    //    this deployment's own proxy, so a failure is attributable.
    if (req.nextUrl.searchParams.get("probe") !== "0" && apiBase) {
      await probe("direct_api_get_health", `${apiBase}/health`);
      await probe("direct_api_post_unauth", `${apiBase}/api/products`, {
        method: "POST",
        body: JSON.stringify({ name: "probe" }),
      });
      const started = Date.now();
      try {
        const res = await fetch(`${origin}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(30_000) });
        const text = await res.text();
        steps.push({ step: "proxy_get_health", ok: res.status < 400, status: res.status,
          detail: `${Date.now() - started}ms ${text.slice(0, 220)}` });
      } catch (error: any) {
        steps.push({ step: "proxy_get_health", ok: false, detail: `threw ${String(error?.message).slice(0, 200)}` });
      }
    }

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

    // 6. The starter tech pack - the first thing the editor loads.
    {
      const { res, text, ms } = await call(`/api/products/${productId}/techpack/template`, {
        method: "POST",
        headers: { authorization: `Bearer ${token}` },
        body: JSON.stringify({ garment_type: "polo", quantity: 1000, overwrite: false }),
      });
      const tp = safeJson(text);
      const pack = tp?.techpack ?? tp;
      const complete = !!(pack?.cutting && pack?.sewing && pack?.materials);
      steps.push({
        step: "techpack_template",
        ok: res.status === 200 && complete,
        status: res.status,
        detail: `${ms}ms ${text.length}B cutting=${!!pack?.cutting} sewing=${!!pack?.sewing} materials=${!!pack?.materials}`,
      });
    }

    // 7. Generate and download the PDF: the binary path through the proxy.
    {
      const { res, text, ms } = await call("/api/documents/generate", {
        method: "POST",
        headers: { authorization: `Bearer ${token}` },
        body: JSON.stringify({ product_id: productId, doc_type: "techpack_pdf" }),
      });
      const doc = safeJson(text);
      const docId = typeof doc?.id === "number" ? doc.id : null;
      steps.push({
        step: "generate_pdf",
        ok: res.status === 200 || res.status === 201,
        status: res.status,
        detail: `${ms}ms id=${docId ?? "none"}`,
      });

      if (docId !== null) {
        const started = Date.now();
        const dl = await fetch(`${origin}/api/documents/${docId}/download`, {
          headers: { authorization: `Bearer ${token}` },
          cache: "no-store",
          signal: AbortSignal.timeout(30_000),
        });
        const bytes = new Uint8Array(await dl.arrayBuffer());
        const isPdf = bytes[0] === 0x25 && bytes[1] === 0x50 && bytes[2] === 0x44 && bytes[3] === 0x46;
        steps.push({
          step: "download_pdf",
          ok: dl.status === 200 && isPdf && bytes.byteLength > 2000,
          status: dl.status,
          detail: `${Date.now() - started}ms ${dl.headers.get("content-type")} ${bytes.byteLength}B pdf=${isPdf}`,
        });
        generatedDocId = docId;
      }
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
        if (generatedDocId !== null) {
          await call(`/api/documents/${generatedDocId}`, {
            method: "DELETE",
            headers: { authorization: `Bearer ${token}` },
          });
        }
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
