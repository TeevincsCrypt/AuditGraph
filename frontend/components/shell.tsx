"use client";
import { BarChart3, Bot, Building2, Database, FileText, FolderSearch, History, LayoutDashboard, Network, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/investigations", label: "Investigations", icon: FolderSearch },
  { href: "/corporate", label: "Corporate Intelligence", icon: Building2 },
  { href: "/graph", label: "Graph Explorer", icon: Network },
  { href: "/data-sources", label: "Data Sources", icon: Database },
  { href: "/investigator", label: "AI Investigator", icon: Bot },
  { href: "/timeline", label: "Timeline", icon: History },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

type Health = { hydradb?: { connected: boolean }; selfgraph_version?: string; demo_data?: boolean };

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [health, setHealth] = useState<Health | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    api<Health>("/api/health").then((h) => { setHealth(h); setDown(false); }).catch(() => setDown(true));
  }, [path]);
  const ok = health?.hydradb?.connected;
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-[#0c0e12] md:flex">
        <Link href="/" className="flex items-center gap-2.5 px-5 pb-4 pt-5">
          <Logo />
          <div>
            <div className="text-[15px] font-semibold tracking-tight">AuditGraph</div>
            <div className="text-[10px] uppercase tracking-wider text-ink-3">Connect the facts</div>
          </div>
        </Link>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link key={href} href={href}
                className={cn("flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
                  active ? "bg-accent/10 text-accent" : "text-ink-2 hover:bg-panel hover:text-ink")}>
                <Icon className="size-4" /> {label}
              </Link>
            );
          })}
        </nav>
        <div className="space-y-1 border-t border-line px-5 py-3 text-[11px] text-ink-3">
          <div className="flex items-center gap-1.5">
            <span className={cn("size-2 rounded-full", down ? "bg-critical" : ok ? "bg-good" : "bg-warning")} />
            {down ? "API unreachable" : ok ? "HydraDB connected" : "Checking HydraDB…"}
          </div>
          {health?.selfgraph_version && <div>SelfGraph {health.selfgraph_version}</div>}
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileNav path={path} />
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 md:px-8">{children}</main>
      </div>
    </div>
  );
}

function MobileNav({ path }: { path: string }) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-line bg-[#0c0e12] px-2 py-2 md:hidden">
      {NAV.map(({ href, label }) => (
        <Link key={href} href={href} className={cn("whitespace-nowrap rounded px-2 py-1 text-xs", (href === "/" ? path === "/" : path.startsWith(href)) ? "bg-accent/10 text-accent" : "text-ink-2")}>{label}</Link>
      ))}
    </div>
  );
}

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="7" fill="#0f2a33" />
      <path d="M9 22 L16 9 L23 22 Z" fill="none" stroke="#22d3ee" strokeWidth="1.6" />
      <line x1="16" y1="9" x2="16" y2="18" stroke="#338ced" strokeWidth="1.4" />
      <circle cx="16" cy="9" r="2.6" fill="#22d3ee" />
      <circle cx="9" cy="22" r="2.6" fill="#338ced" />
      <circle cx="23" cy="22" r="2.6" fill="#338ced" />
      <circle cx="16" cy="18" r="2" fill="#e6e8eb" />
    </svg>
  );
}
