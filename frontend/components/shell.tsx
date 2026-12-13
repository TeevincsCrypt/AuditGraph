"use client";
import { ArrowUpRight, BarChart3, Bot, Building2, Database, FileText, FolderSearch, History, LayoutDashboard, Network, Plus, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const GROUPS = [
  { label: "Workspace", items: [
    { href: "/overview", label: "Overview", icon: LayoutDashboard },
    { href: "/investigations", label: "Investigations", icon: FolderSearch },
    { href: "/investigator", label: "AI Investigator", icon: Bot },
  ] },
  { label: "Intelligence", items: [
    { href: "/corporate", label: "Corporate Intelligence", icon: Building2 },
    { href: "/graph", label: "Graph Explorer", icon: Network },
    { href: "/timeline", label: "Timeline", icon: History },
  ] },
  { label: "Evidence", items: [
    { href: "/data-sources", label: "Data Sources", icon: Database },
    { href: "/reports", label: "Reports", icon: FileText },
    { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  ] },
  { label: "System", items: [{ href: "/settings", label: "Settings", icon: Settings }] },
];
const NAV = GROUPS.flatMap((g) => g.items);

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
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-night text-white md:flex">
        <Link href="/" className="flex items-center gap-2.5 px-6 pb-6 pt-6" title="AuditGraph home">
          <Logo />
          <div>
            <div className="text-base font-extrabold tracking-tight">AUDIT<span className="text-brand">GRAPH</span></div>
            <div className="text-[10px] font-medium uppercase tracking-[0.14em] text-[#9aa0a8]">Connect the facts</div>
          </div>
        </Link>
        <nav className="flex-1 space-y-5 overflow-y-auto px-4">
          {GROUPS.map((g) => (
            <div key={g.label}>
              <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#9aa0a8]">{g.label}</div>
              <div className="space-y-0.5">
                {g.items.map(({ href, label, icon: Icon }) => {
                  const active = path.startsWith(href);
                  return (
                    <Link key={href} href={href} aria-current={active ? "page" : undefined}
                      className={cn("flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] font-medium transition-colors",
                        active ? "bg-night-3 text-white" : "text-[#b4b9c0] hover:bg-night-2 hover:text-white")}>
                      <Icon className={cn("size-4", active && "text-brand")} /> {label}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
        <div className="space-y-3 px-4 pb-5 pt-4">
          <Link href="/investigations" className="flex h-10 items-center justify-center gap-1.5 rounded-xl bg-brand text-xs font-bold uppercase tracking-wider text-ink transition-colors hover:bg-brand-strong">
            <Plus className="size-4" /> New investigation
          </Link>
          <Link href="/benchmarks" className="block rounded-2xl bg-night-2 p-4 transition-colors hover:bg-night-3">
            <div className="flex items-center justify-between text-sm font-bold">Proof, not promises <ArrowUpRight className="size-4 text-brand" /></div>
            <p className="mt-1 text-[11px] leading-relaxed text-[#b4b9c0]">Graph RAG vs vector RAG on FinanceBench: same documents, same model, every number reproducible.</p>
          </Link>
          <div className="px-1 text-[11px] text-[#9aa0a8]">
            <div className="flex items-center gap-1.5 whitespace-nowrap">
              <span className={cn("size-2 shrink-0 rounded-full", down ? "bg-critical" : ok ? "bg-good" : "bg-warning")} />
              {down ? "API unreachable" : ok ? "HydraDB connected" : "Checking HydraDB…"}
            </div>
            {health?.selfgraph_version && <div className="mt-0.5 pl-3.5">SelfGraph {health.selfgraph_version}</div>}
          </div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileNav path={path} />
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-7 md:px-9">{children}</main>
      </div>
    </div>
  );
}

function MobileNav({ path }: { path: string }) {
  return (
    <div className="bg-night md:hidden">
      <Link href="/" className="flex items-center gap-2 px-4 pt-3 text-sm font-extrabold text-white"><Logo size={22} /> AUDIT<span className="-ml-2 text-brand">GRAPH</span></Link>
      <div className="flex gap-1 overflow-x-auto px-2 py-2">
        {NAV.map(({ href, label }) => (
          <Link key={href} href={href} className={cn("whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium", path.startsWith(href) ? "bg-night-3 text-white" : "text-[#b4b9c0]")}>{label}</Link>
        ))}
      </div>
    </div>
  );
}

export function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="9" fill="#f5c400" />
      <path d="M9 22 L16 9 L23 22 Z" fill="none" stroke="#0b0c0e" strokeWidth="1.8" />
      <line x1="16" y1="9" x2="16" y2="18" stroke="#0b0c0e" strokeWidth="1.5" />
      <circle cx="16" cy="9" r="2.8" fill="#0b0c0e" />
      <circle cx="9" cy="22" r="2.8" fill="#0b0c0e" />
      <circle cx="23" cy="22" r="2.8" fill="#0b0c0e" />
      <circle cx="16" cy="18" r="2" fill="#ffffff" stroke="#0b0c0e" strokeWidth="1.2" />
    </svg>
  );
}
