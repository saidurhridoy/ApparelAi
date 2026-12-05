"use client";
export default function Error({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div className="max-w-xl mx-auto px-4 py-24 text-center">
      <h1 className="text-2xl font-bold">Something went wrong</h1>
      <p className="text-sm text-slate-600 mt-2 break-words">{error.message || "Unexpected error."}</p>
      <button onClick={reset} className="mt-5 px-4 py-2 bg-teal-700 text-white rounded">Try again</button>
    </div>
  );
}
