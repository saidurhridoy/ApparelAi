/** @type {import('next').NextConfig} */
// BACKEND_URL must point at the deployed API (e.g. https://ai-merchandiser-bd-api.vercel.app).
// Serverless functions cannot reach another project over localhost.
const RAW_BACKEND = process.env.BACKEND_URL || "http://localhost:8000";
const BACKEND_URL = RAW_BACKEND.startsWith("http") ? RAW_BACKEND : `https://${RAW_BACKEND}`;
const backendOrigin = new URL(BACKEND_URL).origin;

const nextConfig = {
  reactStrictMode: true,
  // All browser API calls go to same-origin /api/* and are proxied to the backend,
  // so the app works behind any preview/production domain without CORS surprises.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendOrigin}/api/:path*` }];
  },
  // Uploads (design references) and generated files travel through our own API.
  experimental: { serverActions: { bodySizeLimit: "12mb" } },
};

module.exports = nextConfig;
