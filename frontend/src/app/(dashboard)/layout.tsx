"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Bot,
  Database,
  Factory,
  KeyRound,
  Sparkles,
  Users,
} from "lucide-react";
import { api, getStoredToken } from "@/lib/api";
import "./globals.css";

const NAV_ITEMS = [
  { href: "/", label: "Command Center", icon: BarChart3 },
  { href: "/copilot", label: "AI Copilot", icon: Bot },
  { href: "/leads", label: "Leads & Segments", icon: Users },
  { href: "/studio", label: "Content Studio", icon: Sparkles },
  { href: "/knowledge", label: "Knowledge & PLC", icon: Database },
];

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [authenticated, setAuthenticated] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);

  useEffect(() => {
    setAuthenticated(Boolean(getStoredToken()));
  }, []);

  const handleQuickDemoAuth = async () => {
    setAuthLoading(true);
    try {
      await api.login("demo@nexusai.io", "demo1234");
      setAuthenticated(true);
      window.location.reload();
    } catch {
      try {
        await api.register("demo@nexusai.io", "Demo Executive", "demo1234");
        setAuthenticated(true);
        window.location.reload();
      } catch (err) {
        alert(err instanceof Error ? err.message : "Authentication failed");
      }
    } finally {
      setAuthLoading(false);
    }
  };

  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#090d16] text-slate-50 antialiased selection:bg-indigo-500/30">
        <div className="flex min-h-screen bg-[#090d16] text-slate-100">
          {/* Left Navigation Sidebar */}
          <aside className="flex w-64 shrink-0 flex-col justify-between border-r border-slate-800/80 bg-[#0d1322] p-4">
            <div>
              <div className="mb-8 flex items-center gap-3 px-2 pt-2">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white shadow-lg shadow-indigo-600/30">
                  <Factory className="h-5 w-5" />
                </div>
                <div>
                  <p className="text-sm font-semibold tracking-tight text-white">
                    NexusAI Marketing
                  </p>
                  <p className="text-[11px] text-slate-400">
                    Gemini + Industrial BI
                  </p>
                </div>
              </div>

              <nav className="space-y-1.5">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const isActive = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                        isActive
                          ? "bg-indigo-600/15 text-indigo-400 ring-1 ring-inset ring-indigo-500/30"
                          : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>

            {/* Auth Status & Quick Demo Session Card */}
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-medium text-slate-300">
                  Session Status
                </span>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                    authenticated
                      ? "bg-emerald-500/15 text-emerald-400"
                      : "bg-amber-500/15 text-amber-400"
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      authenticated ? "bg-emerald-400" : "bg-amber-400"
                    }`}
                  />
                  {authenticated ? "Active JWT" : "Guest"}
                </span>
              </div>
              {!authenticated && (
                <button
                  onClick={handleQuickDemoAuth}
                  disabled={authLoading}
                  className="mt-1 flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  {authLoading ? "Signing in..." : "1-Click Demo Login"}
                </button>
              )}
            </div>
          </aside>

          {/* Main Content Area */}
          <main className="flex-1 overflow-y-auto p-6 lg:p-8">{children}</main>
        </div>
      </body>
    </html>
  );
}
