/** @type {import('next').NextConfig} */
// BACKEND_URL must point at the deployed API (e.g. https://ai-merchandiser-bd-api.vercel.app).
// Serverless functions cannot reach another project over localhost.
const nextConfig = {
  reactStrictMode: true,
  // Browser calls go to same-origin /api/*, which is handled by the explicit route
  // handler in app/api/[...path]/route.ts (not a rewrite). A rewrite makes the
  // platform proxy the hop, so a backend failure surfaces as an opaque
  // FUNCTION_INVOCATION_FAILED page; the route handler returns JSON instead.
  // BACKEND_URL is read there, from the same environment. Uploads (design
  // references) and generated files travel through that route too.
  experimental: { serverActions: { bodySizeLimit: "12mb" } },
};

module.exports = nextConfig;
