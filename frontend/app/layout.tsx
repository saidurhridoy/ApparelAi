import type { Metadata, Viewport } from "next";
import Link from "next/link";
import "./globals.css";
import { AuthProvider } from "@/components/AuthProvider";
import Navbar from "@/components/Navbar";
import FeedbackWidget from "@/components/FeedbackWidget";

export const metadata: Metadata = {
  title: { default: "AI Merchandiser BD", template: "%s · AI Merchandiser BD" },
  description: "AI-powered tech packs, fabric consumption and FOB costing for the Bangladesh garment industry.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <AuthProvider>
          <Navbar />
          <main className="flex-1">{children}</main>
          <FeedbackWidget />
          <footer className="border-t bg-white">
            <div className="max-w-7xl mx-auto px-4 py-6 text-xs text-slate-500 flex flex-wrap gap-x-6 gap-y-2 justify-between">
              <span>© {new Date().getFullYear()} AI Merchandiser BD · Built for the Bangladesh garment industry</span>
              <span className="flex flex-wrap gap-4">
                <a href="https://github.com/saidurhridoy/ApparelAi" target="_blank" rel="noreferrer" className="hover:text-teal-700">GitHub</a>
                <Link href="/pricing" className="hover:text-teal-700">Plans (all free)</Link>
                <Link href="/calculators/fabric" className="hover:text-teal-700">Fabric calculator</Link>
                <Link href="/calculators/costing" className="hover:text-teal-700">Costing calculator</Link>
              </span>
            </div>
          </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
