"use client";
import { AlertOctagon, AlertTriangle, ArrowLeftRight, ArrowRight, ArrowUpRight, Bot, Download, FileText, History, Info, Network, Play, Plus, Settings } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PairBars } from "@/components/charts";
import { Badge, Button, Card, Empty, ErrorBox, Loading, PageHeader, Severity, Stat } from "@/components/ui";
import { useWorkspaceInfo } from "@/components/workspace";
import { download, post, type Indicator, type Job } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn, fmtTs, titleCase } from "@/lib/utils";

type Stats = {
  entities: number; relations: number; companies: number; people: number; documents_processed: number; documents_failed: number;
  active_investigations: number; risk_indicators: number; risk_by_severity: Record<string, number>; risk_by_category: Record<string, number>;
  discovered_connections: number; hydradb_raw_counts: Record<string, number>; recent_jobs: Job[]; demo_data: boolean;
  recent_questions: { id: string; question: string; created_at: number; confidence: string }[];
};
type TimelineEvent = { id: string; type: string; from_name: string; to_name: string; when: string | null; properties: Record<string, any> };

const pct = (x: number | null | undefined) => (x == null ? "–" : `${(x * 100).toFixed(1)}%`);
const p1 = (x: number | null | undefined) => (x == null ? 0 : Math.round(x * 1000) / 10);
const SEV_ORDER = ["high", "medium", "low"] as const;
const SEV_DOT: Record<string, string> = { high: "bg-critical", medium: "bg-serious", low: "bg-warning" };

export default function Overview() {
  const stats = useApi<Stats>("/api/stats");
  const risk = useApi<{ indicators: Indicator[]; disclaimer: string }>("/api/risk");
  const bench = useApi<{ available: boolean; metrics?: any; retrieval?: any }>("/api/benchmark");
  const timeline = useApi<{ events: TimelineEvent[] }>("/api/timeline");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const { hasAdminKey } = useWorkspaceInfo();
  const s = stats.data;

  async function loadDemo() {
    setBusy(true);
    try {
      await post("/api/demo/load");
      setMsg("Demo ingestion queued. Follow progress on Data Sources.");
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Overview" description="Ownership, directorships and money flows that SelfGraph extracted from filings into HydraDB, with rule-based risk leads you can trace back to sources."
        actions={<>
          <Button onClick={() => download("/api/report.pdf", "auditgraph-overview.pdf")}><Download className="size-4" /> Overview report (PDF)</Button>
          <Link href="/investigations" className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-brand px-4 text-xs font-semibold uppercase tracking-[0.1em] text-ink transition-colors hover:bg-brand-strong"><Plus className="size-4" /> New investigation</Link>
        </>} />
      {stats.error && <ErrorBox error={stats.error} onRetry={stats.reload} />}
      {stats.loading && !s && <Loading />}
      {s && s.entities === 0 && !s.demo_data && <Onboarding s={s} />}
      {s && s.entities === 0 && s.demo_data && (
        <Card className="mb-4"><Empty>
          The demo graph is empty.{" "}
          {hasAdminKey ? <Button className="ml-2" variant="primary" size="sm" loading={busy} onClick={loadDemo}><Play className="size-3.5" /> Load fictional demo dataset</Button>
            : "A maintainer needs to load the fictional demo dataset."}
          {msg && <div className="mt-2 text-xs">{msg}</div>}
        </Empty></Card>
      )}
      {s && (s.entities > 0 || s.demo_data) && (
        <>
          <div className="grid gap-5 xl:grid-cols-12">
            <Hero s={s} />
            <Card title="Retrieval quality" subtitle="FinanceBench, all questions · share found, higher is better" className="xl:col-span-5"
              action={<Link href="/benchmarks" className="text-xs font-semibold text-accent hover:underline">Details</Link>}>
              {bench.loading && <Loading />}
              {bench.data && !bench.data.available && <Empty>No benchmark run recorded yet. Run <code className="text-accent">make eval</code>.</Empty>}
              {bench.data?.available && <BenchCard m={bench.data.metrics} r={bench.data.retrieval} />}
            </Card>
          </div>

          <div className="mt-5 grid gap-5 xl:grid-cols-12">
            <Categories s={s} indicators={risk.data?.indicators ?? []} />
            <Card title="Money movements" subtitle="Bank transfers from transaction records, newest first" className="xl:col-span-7"
              action={<Link href="/timeline" className="text-xs font-semibold text-accent hover:underline">Timeline</Link>}>
              {timeline.loading && <Loading />}
              {timeline.error && <ErrorBox error={timeline.error} onRetry={timeline.reload} />}
              {timeline.data && <Transfers events={timeline.data.events} />}
            </Card>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-4 lg:grid-cols-5">
            <Stat label="Entities in graph" value={s.entities} hint={`${s.companies} companies · ${s.people} people`} href="/corporate" />
            <Stat label="Relationships" value={s.relations} hint="current, source-backed" href="/graph" />
            <Stat label="Documents processed" value={s.documents_processed} hint={s.documents_failed ? `${s.documents_failed} failed` : "no failures"} href="/data-sources" />
            <Stat label="Discovered connections" value={s.discovered_connections} hint="shared directors + related parties" href="/graph" />
            <Stat label="Active investigations" value={s.active_investigations} hint="open case files" href="/investigations" />
          </div>

          <div id="risks" className="mt-5 grid scroll-mt-6 gap-5 xl:grid-cols-12">
            <Card title="Highest-severity leads" className="xl:col-span-8" action={<Link href="/graph" className="text-xs font-semibold text-accent hover:underline">Open graph</Link>}>
              {risk.loading && <Loading />}
              {risk.data && (
                <ul className="divide-y divide-line">
                  {risk.data.indicators.filter((i) => i.severity !== "low").slice(0, 8).map((i) => (
                    <li key={i.id} className="flex items-start gap-3 py-3">
                      <Severity level={i.severity} />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm text-ink">{i.title}</div>
                        <div className="mt-0.5 text-xs text-ink-3">{titleCase(i.category)} · {(i.entity_names || []).slice(0, 4).join(", ")}</div>
                      </div>
                      <Link href={`/graph?focus=${encodeURIComponent(i.entities[0])}`} className="shrink-0 text-xs font-semibold text-accent hover:underline">Trace <ArrowRight className="inline size-3" /></Link>
                    </li>
                  ))}
                </ul>
              )}
              {risk.data && <p className="mt-3 text-[11px] text-ink-3">{risk.data.disclaimer}</p>}
            </Card>
            <div className="space-y-5 xl:col-span-4">
              <Card title="Recent ingestion" action={<Link href="/data-sources" className="text-xs font-semibold text-accent hover:underline">All</Link>}>
                {s.recent_jobs.length === 0 ? <Empty>No documents yet.</Empty> : (
                  <ul className="space-y-2 text-sm">
                    {s.recent_jobs.slice(0, 6).map((j) => (
                      <li key={j.id} className="flex items-center justify-between gap-2">
                        <span className="truncate text-ink-2">{j.filename}</span>
                        <Badge tone={j.status === "completed" ? "good" : j.status === "failed" ? "bad" : "accent"}>{j.status}</Badge>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card title="Recent questions" action={<Link href="/investigator" className="text-xs font-semibold text-accent hover:underline">Ask</Link>}>
                {s.recent_questions.length === 0 ? <Empty>No questions asked yet.</Empty> : (
                  <ul className="space-y-2.5 text-sm">
                    {s.recent_questions.map((q) => (
                      <li key={q.id}>
                        <Link href={`/investigator?q=${q.id}`} className="line-clamp-2 text-ink-2 hover:text-ink">{q.question}</Link>
                        <div className="text-[11px] text-ink-3">{fmtTs(q.created_at)} · confidence {q.confidence}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
          <p className="mt-6 text-[11px] text-ink-3">HydraDB raw node counts in this namespace: {Object.entries(s.hydradb_raw_counts).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
        </>
      )}
    </div>
  );
}

/** Black summary card: live risk-lead count, severity split, graph size, and working shortcuts. */
function Hero({ s }: { s: Stats }) {
  const sev = s.risk_by_severity;
  const actions = [
    { href: "/graph", label: "Graph", icon: Network },
    { href: "/timeline", label: "Timeline", icon: History },
    { href: "/reports", label: "Reports", icon: FileText },
    { href: "/settings", label: "Settings", icon: Settings },
  ];
  return (
    <section className="flex flex-col overflow-hidden rounded-2xl bg-night text-white shadow-card xl:col-span-7">
      <div className="flex flex-1 flex-wrap items-start justify-between gap-5 p-7 pb-6">
        <div>
          <div className="text-[13px] text-[#9aa0a8]">Risk leads to review</div>
          <div className="tabular mt-1 text-[56px] font-light leading-none tracking-tight">{s.risk_indicators}</div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link href="/investigator" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#33373d] bg-night-2 px-3.5 text-[11px] font-medium uppercase tracking-[0.12em] transition-colors hover:border-brand"><ArrowUpRight className="size-3.5" /> Ask investigator</Link>
            <a href="#risks" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#33373d] bg-night-2 px-3.5 text-[11px] font-medium uppercase tracking-[0.12em] transition-colors hover:border-brand"><ArrowRight className="size-3.5 rotate-90" /> Review leads</a>
          </div>
          <div className="mt-6 flex gap-7">
            {SEV_ORDER.map((k) => {
              const Icon = k === "high" ? AlertOctagon : k === "medium" ? AlertTriangle : Info;
              return (
                <div key={k}>
                  <div className="flex items-center gap-1.5 text-[13px] text-[#b4b9c0]"><Icon className="size-3.5" style={{ color: k === "high" ? "#ff6b6b" : k === "medium" ? "#f18a59" : "#fbb315" }} />{titleCase(k)}</div>
                  <div className="tabular mt-0.5 text-2xl font-medium">{sev[k] || 0}</div>
                </div>
              );
            })}
          </div>
        </div>
        <div className="relative h-[200px] w-full max-w-[210px] overflow-hidden rounded-2xl bg-brand p-4 text-ink sm:w-[210px]">
          <svg className="absolute bottom-0 left-0" width="210" height="90" viewBox="0 0 210 90" aria-hidden><path d="M0 40 L140 0 L165 90 L0 90 Z" fill="#e5481f" /></svg>
          <div className="relative flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.1em]"><span>HydraDB graph</span><Bot className="size-4" /></div>
          <div className="relative mt-4 text-[13px] font-medium">{s.entities} entities</div>
          <div className="relative text-[13px] font-medium">{s.relations} relationships</div>
          <div className="relative mt-14 text-[11px] font-semibold text-white">{s.documents_processed} {s.documents_processed === 1 ? "document" : "documents"}</div>
        </div>
      </div>
      <nav className="grid grid-cols-4 border-t border-[#23262b]">
        {actions.map(({ href, label, icon: Icon }, i) => (
          <Link key={href} href={href} className={cn("flex items-center justify-center gap-2 py-3.5 text-[13px] text-[#d5d8dc] transition-colors hover:bg-night-2 hover:text-white", i > 0 && "border-l border-[#23262b]")}>
            <Icon className="size-4" strokeWidth={1.6} /> {label}
          </Link>
        ))}
      </nav>
    </section>
  );
}

function BenchCard({ m, r }: { m: any; r: any }) {
  const [table, setTable] = useState(false);
  const rv = r?.systems?.vector_rag, rg = r?.systems?.graph_rag;
  if (!rv || !rg) return <Empty>No retrieval results yet. Run <code className="text-accent">make eval-retrieval</code>.</Empty>;
  const T = (k: string) => [rv.page_recall_by_type?.[k], rg.page_recall_by_type?.[k]];
  const rows = [
    { label: "Doc", full: "Retrieved the right filing", v: rv.doc_hit_rate, g: rg.doc_hit_rate },
    { label: "Prec", full: "Chunks from the right filing", v: rv.doc_precision_at_k, g: rg.doc_precision_at_k },
    { label: "Page", full: "Gold evidence pages found", v: rv.evidence_page_recall_at_k, g: rg.evidence_page_recall_at_k },
    { label: "Any", full: "At least one gold page", v: rv.any_gold_page_rate, g: rg.any_gold_page_rate },
    { label: "Metr", full: "Page recall: metrics-generated questions", v: T("metrics-generated")[0], g: T("metrics-generated")[1] },
    { label: "Dom", full: "Page recall: domain-relevant questions", v: T("domain-relevant")[0], g: T("domain-relevant")[1] },
    { label: "Novel", full: "Page recall: novel-generated questions", v: T("novel-generated")[0], g: T("novel-generated")[1] },
  ];
  const v = m?.systems?.vector_rag, g = m?.systems?.graph_rag;
  return (
    <div>
      {table ? (
        <table className="w-full text-left text-[13px]">
          <caption className="sr-only">Retrieval metrics, Graph RAG vs Vector RAG</caption>
          <thead><tr className="border-b border-line text-[11px] uppercase tracking-wide text-ink-3"><th className="py-1.5 font-semibold">Measure</th><th className="py-1.5 font-semibold">Graph</th><th className="py-1.5 font-semibold">Vector</th></tr></thead>
          <tbody className="divide-y divide-line">{rows.map((x) => <tr key={x.label}><td className="py-1.5 text-ink-2">{x.full}</td><td className="tabular font-medium">{pct(x.g)}</td><td className="tabular">{pct(x.v)}</td></tr>)}</tbody>
        </table>
      ) : (
        <PairBars data={rows.map((x) => ({ label: x.label, full: x.full, graph: p1(x.g), vector: p1(x.v) }))} />
      )}
      <div className="mt-3 flex items-center justify-between gap-2 text-xs text-ink-3">
        <span>n = {r.n_questions} · top-{r.top_k} · no LLM</span>
        <button type="button" onClick={() => setTable((t) => !t)} className="font-semibold text-accent hover:underline">{table ? "Show chart" : "Show as table"}</button>
      </div>
      {v && g ? (
        <div className="mt-3 rounded-xl bg-panel-2 px-3 py-2 text-xs text-ink-2">Answer accuracy (n = {m.n_questions}{m.partial ? ", partial run" : m.subset ? ", subset" : ""}): Graph RAG <b className="text-ink">{pct(g.accuracy)}</b> · Vector RAG <b className="text-ink">{pct(v.accuracy)}</b></div>
      ) : (
        <div className="mt-3 rounded-xl bg-panel-2 px-3 py-2 text-xs text-ink-2">Answer accuracy appears here once the LLM run is committed.</div>
      )}
    </div>
  );
}

/** Risk leads by category: severity split bar (status colors + labels) and one chip per category. */
function Categories({ s, indicators }: { s: Stats; indicators: Indicator[] }) {
  const total = s.risk_indicators || 1;
  const top: Record<string, string> = {};
  for (const i of indicators) {
    const cur = top[i.category];
    if (!cur || SEV_ORDER.indexOf(i.severity as any) < SEV_ORDER.indexOf(cur as any)) top[i.category] = i.severity;
  }
  const cats = Object.entries(s.risk_by_category).sort((a, b) => b[1] - a[1]);
  return (
    <Card title="Risk categories" subtitle="Rule-based leads, not findings of wrongdoing" className="xl:col-span-5">
      <div className="flex h-2.5 w-full gap-[3px] overflow-hidden rounded-full">
        {SEV_ORDER.map((k) => (s.risk_by_severity[k] ? <div key={k} className={SEV_DOT[k]} title={`${titleCase(k)}: ${s.risk_by_severity[k]}`} style={{ width: `${(s.risk_by_severity[k] / total) * 100}%` }} /> : null))}
      </div>
      <div className="mt-2 flex flex-wrap gap-3 text-xs text-ink-2">
        {SEV_ORDER.map((k) => <span key={k} className="flex items-center gap-1.5"><Severity level={k} /><span className="tabular">{s.risk_by_severity[k] || 0}</span></span>)}
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        {cats.map(([k, n]) => (
          <span key={k} className="inline-flex items-center gap-2 rounded-lg border border-line bg-panel px-2.5 py-1.5 text-[13px] text-ink" title={`Highest severity: ${titleCase(top[k] || "low")}`}>
            <span className={cn("size-2 rounded-full", SEV_DOT[top[k] || "low"])} />{titleCase(k)} <span className="tabular text-ink-3">{Math.round((n / total) * 100)}%</span>
          </span>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-ink-3">Dot shows the highest severity in each category; the percentage is its share of all {s.risk_indicators} leads.</p>
    </Card>
  );
}

function Transfers({ events }: { events: TimelineEvent[] }) {
  // Only transfers from transaction records: they carry an exact amount and a transaction ID. Amounts extracted from
  // narrative text can lose their unit ("GBP 58 million" -> 58), so those stay in the graph and timeline views.
  const rows = events.filter((e) => e.type === "TRANSFERRED_TO" && e.properties?.txn_id).sort((a, b) => String(b.when).localeCompare(String(a.when))).slice(0, 6);
  if (!rows.length) return <Empty>No transfers in the graph yet.</Empty>;
  const money = (n: number, c: string) => { try { return new Intl.NumberFormat("en-GB", { style: "currency", currency: c || "GBP", notation: "compact", maximumFractionDigits: 2 }).format(n); } catch { return `${n} ${c}`; } };
  return (
    <ul className="divide-y divide-line">
      {rows.map((e) => (
        <li key={e.id} className="grid grid-cols-[auto_1fr_auto] items-center gap-3 py-2.5 sm:grid-cols-[auto_1.4fr_1fr_auto]">
          <span className="grid size-8 place-items-center rounded-lg bg-panel-2"><ArrowLeftRight className="size-4 text-ink-2" /></span>
          <div className="min-w-0">
            <div className="truncate text-sm text-ink">{e.from_name} → {e.to_name}</div>
            <div className="text-[11px] text-ink-3">{e.properties?.txn_id} · {e.properties?.reference}</div>
          </div>
          <div className="hidden text-[13px] text-ink-2 sm:block">{e.when ? new Date(e.when).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "–"}</div>
          <div className="tabular text-right text-sm font-medium text-ink">{money(Number(e.properties?.amount), e.properties?.currency)}</div>
        </li>
      ))}
    </ul>
  );
}

/** First run of a private workspace: what to upload and what happens to it. */
function Onboarding({ s }: { s: Stats }) {
  const pending = s.recent_jobs.filter((j) => j.status !== "completed" && j.status !== "failed").length;
  const steps = [
    { n: 1, title: "Upload evidence", body: "Annual reports, filings or board minutes (PDF, TXT, MD) and registers or bank exports (CSV, JSON). SelfGraph turns them into a graph in your own HydraDB namespace.", href: "/data-sources", cta: "Go to Data Sources" },
    { n: 2, title: "Ask the AI Investigator", body: "Questions about ownership, directors and money flows. Every answer shows its graph path and the source passages it relied on.", href: "/investigator", cta: "Open the investigator" },
    { n: 3, title: "Open an investigation", body: "Group the entities under review, save answers and notes, and export a PDF case report.", href: "/investigations", cta: "New investigation" },
  ];
  return (
    <Card className="mb-5" title="Your private workspace is empty" subtitle={pending ? `${pending} document(s) processing — the graph fills in as they finish.` : "Three steps to your first finding. Want to see it working first? Switch to Demo in the sidebar."}>
      <ol className="grid gap-4 md:grid-cols-3">
        {steps.map((st) => (
          <li key={st.n} className="rounded-xl border border-line p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-ink"><span className="grid size-6 place-items-center rounded-full bg-brand text-xs">{st.n}</span>{st.title}</div>
            <p className="mt-2 text-xs leading-relaxed text-ink-2">{st.body}</p>
            <Link href={st.href} className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline">{st.cta} <ArrowRight className="size-3.5" /></Link>
          </li>
        ))}
      </ol>
      {s.documents_failed > 0 && <p className="mt-3 text-xs text-critical-ink">{s.documents_failed} upload(s) failed — see Data Sources for the reason.</p>}
    </Card>
  );
}
