import Link from "next/link";
export default function NotFound() {
  return (
    <div className="max-w-xl mx-auto px-4 py-24 text-center">
      <h1 className="text-3xl font-bold">Page not found</h1>
      <p className="text-sm text-slate-600 mt-2">The page you are looking for does not exist.</p>
      <Link href="/dashboard" className="inline-block mt-5 px-4 py-2 bg-teal-700 text-white rounded">Go to dashboard</Link>
    </div>
  );
}
