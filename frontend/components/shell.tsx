"use client";
import { BarChart3, Bot, Building2, ChevronDown, Database, FileText, FolderSearch, History, LayoutDashboard, Network, Settings, ShieldCheck, Waypoints, Briefcase } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { WorkspaceBanner, WorkspaceSwitcher } from "@/components/workspace";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type Item = { href: string; label: string; icon: typeof LayoutDashboard; badge?: keyof Counts };
type Group = { label: string; icon: typeof LayoutDashboard; items: Item[] };
type Counts = { active_investigations?: number; documents_failed?: number; high_risk?: number };

const GROUPS: (Group | Item)[] = [
  { label: "Workspace", icon: Briefcase, items: [
    { href: "/overview", label: "Overview", icon: LayoutDashboard, badge: "high_risk" },
    { href: "/investigations", label: "Investigations", icon: FolderSearch, badge: "active_investigations" },
    { href: "/investigator", label: "AI Investigator", icon: Bot },
  ] },
  { label: "Intelligence", icon: Waypoints, items: [
    { href: "/corporate", label: "Corporate", icon: Building2 },
    { href: "/graph", label: "Graph Explorer", icon: Network },
    { href: "/timeline", label: "Timeline", icon: History },
  ] },
  { label: "Evidence", icon: ShieldCheck, items: [
    { href: "/data-sources", label: "Data Sources", icon: Database, badge: "documents_failed" },
    { href: "/reports", label: "Reports", icon: FileText },
    { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  ] },
  { href: "/settings", label: "Settings", icon: Settings },
];
const NO_BANNER = ["/benchmarks"]; // the benchmark uses real SEC filings, not either workspace
const isGroup = (g: Group | Item): g is Group => "items" in g;
const NAV: Item[] = GROUPS.flatMap((g) => (isGroup(g) ? g.items : [g]));
const BADGE_TITLE: Record<keyof Counts, string> = { high_risk: "high-severity risk leads", active_investigations: "active investigations", documents_failed: "failed documents" };

type Health = { hydradb?: { connected: boolean }; selfgraph_version?: string; demo_data?: boolean };

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [health, setHealth] = useState<Health | null>(null);
  const [counts, setCounts] = useState<Counts>({});
  const [down, setDown] = useState(false);
  const activeGroup = GROUPS.find((g) => isGroup(g) && g.items.some((i) => path.startsWith(i.href)))?.label;
  const [open, setOpen] = useState<Record<string, boolean>>({});
  useEffect(() => {
    api<Health>("/api/health").then((h) => { setHealth(h); setDown(false); }).catch(() => setDown(true));
    api<{ active_investigations: number; documents_failed: number; risk_by_severity: Record<string, number> }>("/api/stats")
      .then((s) => setCounts({ active_investigations: s.active_investigations, documents_failed: s.documents_failed, high_risk: s.risk_by_severity?.high || 0 }))
      .catch(() => {});
  }, [path]);
  const ok = health?.hydradb?.connected;
  const isOpen = (label: string) => open[label] ?? label === activeGroup;

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-night text-white md:flex">
        <Link href="/" className="flex items-center gap-2.5 px-7 pb-6 pt-8" title="AuditGraph home">
          <Logo size={26} />
          <span className="text-[15px] font-semibold tracking-[0.12em]">AUDITGRAPH</span>
        </Link>
        <WorkspaceSwitcher />
        <nav className="flex-1 space-y-1 overflow-y-auto px-4">
          {GROUPS.map((g) => {
            if (!isGroup(g)) return <NavLink key={g.href} item={g} active={path.startsWith(g.href)} />;
            const expanded = isOpen(g.label);
            const GIcon = g.icon;
            return (
              <div key={g.label}>
                <button type="button" aria-expanded={expanded} onClick={() => setOpen((o) => ({ ...o, [g.label]: !expanded }))}
                  className={cn("flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-[14px] transition-colors",
                    g.label === activeGroup ? "bg-night-3 text-white" : "text-[#a7acb3] hover:bg-night-2 hover:text-white")}>
                  <GIcon className="size-[18px]" strokeWidth={1.6} /> {g.label}
                  <ChevronDown className={cn("ml-auto size-4 transition-transform", !expanded && "-rotate-90")} />
                </button>
                {expanded && (
                  <div className="relative ml-[22px] mt-1 space-y-0.5 border-l border-[#3a3e45] pl-0">
                    {g.items.map((it) => {
                      const active = path.startsWith(it.href);
                      const Icon = it.icon;
                      const n = it.badge ? counts[it.badge] : 0;
                      return (
                        <Link key={it.href} href={it.href} aria-current={active ? "page" : undefined}
                          className={cn("relative flex items-center gap-2.5 py-2 pl-6 pr-2 text-[13px] transition-colors before:absolute before:left-0 before:top-1/2 before:h-px before:w-4 before:bg-[#3a3e45]",
                            active ? "text-white" : "text-[#9aa0a8] hover:text-white")}>
                          <Icon className={cn("size-4", active && "text-brand")} strokeWidth={1.6} /> {it.label}
                          {!!n && <span title={`${n} ${BADGE_TITLE[it.badge!]}`} className="ml-auto grid size-5 place-items-center rounded-full bg-[#e5481f] text-[10px] font-semibold text-white">{n}</span>}
                        </Link>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </nav>
        <div className="mx-4 mb-5 border-t border-[#2a2d32] px-3 pt-5">
          <div className="text-[14px] font-medium">See the proof</div>
          <p className="mt-1 text-[12px] leading-relaxed text-[#9aa0a8]">Graph RAG vs vector RAG on FinanceBench, with the same documents and the same model. Every number is reproducible.</p>
          <Link href="/benchmarks" className="mt-3 flex h-9 items-center justify-center rounded-lg bg-night-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-white transition-colors hover:bg-[#30343a]">View benchmark</Link>
          <div className="mt-4 text-[11px] text-[#8a9098]">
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
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-8 md:px-10">
          {!NO_BANNER.some((p) => path.startsWith(p)) && <WorkspaceBanner />}
          {children}
        </main>
      </div>
    </div>
  );
}

function NavLink({ item, active }: { item: Item; active: boolean }) {
  const Icon = item.icon;
  return (
    <Link href={item.href} aria-current={active ? "page" : undefined}
      className={cn("flex items-center gap-3 rounded-xl px-3 py-2.5 text-[14px] transition-colors", active ? "bg-night-3 text-white" : "text-[#a7acb3] hover:bg-night-2 hover:text-white")}>
      <Icon className={cn("size-[18px]", active && "text-brand")} strokeWidth={1.6} /> {item.label}
    </Link>
  );
}

function MobileNav({ path }: { path: string }) {
  return (
    <div className="bg-night md:hidden">
      <Link href="/" className="flex items-center gap-2 px-4 pb-3 pt-3 text-sm font-semibold tracking-[0.12em] text-white"><Logo size={22} /> AUDITGRAPH</Link>
      <WorkspaceSwitcher />
      <div className="flex gap-1 overflow-x-auto px-2 py-2">
        {NAV.map(({ href, label }) => (
          <Link key={href} href={href} className={cn("whitespace-nowrap rounded-lg px-2.5 py-1 text-xs", path.startsWith(href) ? "bg-night-3 text-white" : "text-[#a7acb3]")}>{label}</Link>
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
