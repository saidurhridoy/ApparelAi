// Server-side proxy for every browser call to /api/*.
//
// Why not a next.config rewrite? A rewrite hands the request to the platform proxy,
// and when the hop to the backend fails the browser receives a bare
// "FUNCTION_INVOCATION_FAILED" page with a long opaque id — no JSON, no status, no
// way for the app to explain itself. A real route handler lets us:
//   * stream the body through (JSON, multipart uploads, form posts),
//   * pass the backend status and headers back untouched (401, 409, PDF/Excel
//     downloads with Content-Disposition),
//   * and turn a failed hop into an honest JSON 502 the UI can show.
//
// It also keeps everything same-origin, so no CORS is involved for browser traffic.

import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const RAW = process.env.BACKEND_URL || "http://localhost:8000";
const BACKEND = RAW.startsWith("http") ? RAW : `https://${RAW}`;

// Headers that describe *our* hop and must not be forwarded verbatim.
const HOP_BY_HOP = new Set([
  "host", "connection", "keep-alive", "transfer-encoding", "upgrade",
  "content-length", "accept-encoding", "proxy-authorization", "te", "trailer",
]);

function forwardedHeaders(req: NextRequest): Headers {
  const out = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) out.set(key, value);
  });
  // Ask for an uncompressed body. We buffer and re-send the bytes ourselves, so a
  // compressed upstream body would be decoded by fetch while the headers still
  // claimed gzip - the browser then fails on a payload that is plain JSON. Small
  // responses hid it; a tech pack (~19 KB) broke with "terminated".
  out.set("accept-encoding", "identity");
  return out;
}

async function proxy(req: NextRequest, ctx: { params: { path?: string[] } }) {
  const segments = ctx.params.path ?? [];
  const search = req.nextUrl.search || "";
  const target = `${BACKEND}/api/${segments.join("/")}${search}`;

  const method = req.method.toUpperCase();
  const hasBody = !(method === "GET" || method === "HEAD");

  // Read the body once. Generated files are small (KBs) and uploads are capped at
  // 10 MB by the API, so buffering is simpler and safer than piping a stream that
  // can be reset mid-flight by the platform.
  let body: ArrayBuffer | undefined;
  if (hasBody) {
    body = await req.arrayBuffer();
  }

  const payload = body && body.byteLength > 0 ? body : undefined;

  // A cold function on the far side can fail the very first request. Retry once,
  // and only for a read: a POST that throws may already have reached the backend,
  // and silently repeating it could create the same product twice.
  const attempt = async (signal: AbortSignal) =>
    fetch(target, {
      method,
      headers: forwardedHeaders(req),
      body: payload,
      redirect: "manual",
      signal,
      cache: "no-store",
    });

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 55_000);

  try {
    let upstream: Response;
    try {
      upstream = await attempt(controller.signal);
    } catch (first: any) {
      const retryable = method === "GET" || method === "HEAD";
      if (first?.name === "AbortError" || !retryable) throw first;
      console.warn(`[api-proxy] ${method} ${target} retrying after:`, first?.message || first);
      await new Promise((r) => setTimeout(r, 350));
      upstream = await attempt(controller.signal);
    }

    const responseHeaders = new Headers();
    const body = await upstream.arrayBuffer();
    upstream.headers.forEach((value, key) => {
      const name = key.toLowerCase();
      // Both describe the upstream wire format, not the buffer we hand back:
      // fetch has already decoded it and the runtime sets its own length. Keeping
      // content-encoding made large JSON responses unreadable to the browser.
      if (name !== "content-length" && name !== "content-encoding") {
        responseHeaders.set(key, value);
      }
    });

    return new Response(body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (error: any) {
    const aborted = error?.name === "AbortError" ||
      /aborted|timeout/i.test(String(error?.message || ""));
    // Logged server-side (visible in the Next logs) so an incident is debuggable.
    console.error(`[api-proxy] ${method} ${target} failed:`, error);
    return Response.json(
      {
        detail: aborted
          ? "The server took too long to answer. Please try again."
          : "We could not reach the application server just now. Nothing you entered was lost — please try again in a moment.",
        proxy_error: aborted ? "timeout" : "upstream_unreachable",
        path: `/api/${segments.join("/")}`,
      },
      { status: 502, headers: { "cache-control": "no-store" } },
    );
  } finally {
    clearTimeout(timeout);
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
