"use client";
import { AlertOctagon, AlertTriangle, ArrowRight, Bot, Download, Info, Network, Play } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { HBar, SeverityBar } from "@/components/charts";
import { Badge, Button, Card, Empty, ErrorBox, Loading, PageHeader, Severity, Stat, SyntheticBanner } from "@/components/ui";
import { download, post, type Indicator, type Job } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtTs, titleCase } from "@/lib/utils";

type Stats = {
  entities: number; relations: number; companies: number; people: number; documents_processed: number; documents_failed: number;
  active_investigations: number; risk_indicators: number; risk_by_severity: Record<string, number>; risk_by_category: Record<string, number>;
  discovered_connections: number; hydradb_raw_counts: Record<string, number>; recent_jobs: Job[]; demo_data: boolean;
  recent_questions: { id: string; question: string; created_at: number; confidence: string }[];
};

export default function Overview() {
  const stats = useApi<Stats>("/api/stats");
  const risk = useApi<{ indicators: Indicator[]; disclaimer: string }>("/api/risk");
  const bench = useApi<{ available: boolean; metrics?: any; retrieval?: any }>("/api/benchmark");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const s = stats.data;

  async function loadDemo() {
    setBusy(true);
    try {
      await post("/api/demo/load");
      setMsg("Demo ingestion queued — follow progress on Data Sources.");
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Overview" description="Corporate relationships, ownership and money flows extracted from filings into a HydraDB knowledge graph by SelfGraph, with rule-based risk leads you can trace back to sources."
        actions={<Button onClick={() => download("/api/report.pdf", "auditgraph-overview.pdf")}><Download className="size-4" /> Overview report (PDF)</Button>} />
      {s?.demo_data && <SyntheticBanner />}
      {stats.error && <ErrorBox error={stats.error} onRetry={stats.reload} />}
      {stats.loading && !s && <Loading />}
      {s && s.entities === 0 && (
        <Card className="mb-4"><Empty>
          The graph is empty. <Button className="ml-2" variant="primary" size="sm" loading={busy} onClick={loadDemo}><Play className="size-3.5" /> Load fictional demo dataset</Button>
          {msg && <div className="mt-2 text-xs">{msg}</div>}
        </Empty></Card>
      )}
      {s && (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            <Hero s={s} />
            <Card title="Benchmark" subtitle="FinanceBench · Graph RAG vs Vector RAG" action={<Link href="/benchmarks" className="text-xs font-semibold text-accent hover:underline">Details</Link>}>
              {bench.loading && <Loading />}
              {bench.data && !bench.data.available && <Empty>No benchmark run recorded yet. Run <code className="text-accent">make eval</code>.</Empty>}
              {bench.data?.available && <BenchSummary m={bench.data.metrics} r={bench.data.retrieval} />}
            </Card>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Stat label="Entities in graph" value={s.entities} hint={`${s.companies} companies · ${s.people} people`} href="/corporate" />
            <Stat label="Relationships" value={s.relations} hint="current, source-backed" href="/graph" />
            <Stat label="Documents processed" value={s.documents_processed} hint={s.documents_failed ? `${s.documents_failed} failed` : "no failures"} href="/data-sources" />
            <Stat label="Discovered connections" value={s.discovered_connections} hint="shared directors + related parties" href="/graph" />
            <Stat label="Active investigations" value={s.active_investigations} hint="open case files" href="/investigations" />
          </div>
          <div className="mt-4">
            <Card title="Risk indicators by category" subtitle="Rule-based leads, not findings of wrongdoing">
              <HBar data={Object.entries(s.risk_by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: titleCase(k), value: v }))} />
              <div className="mt-3">
                <SeverityBar by={s.risk_by_severity} />
                <div className="mt-2 flex gap-3 text-xs text-ink-2">
                  {(["high", "medium", "low"] as const).map((k) => <span key={k} className="flex items-center gap-1.5"><Severity level={k} /> <span className="tabular">{s.risk_by_severity[k] || 0}</span></span>)}
                </div>
              </div>
            </Card>
          </div>
          <div id="risks" className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card title="Highest-severity leads" className="lg:col-span-2" action={<Link href="/graph" className="text-xs font-semibold text-accent hover:underline">Open graph</Link>}>
              {risk.loading && <Loading />}
              {risk.data && (
                <ul className="divide-y divide-line">
                  {risk.data.indicators.filter((i) => i.severity !== "low").slice(0, 8).map((i) => (
                    <li key={i.id} className="flex items-start gap-3 py-2.5">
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
            <div className="space-y-4">
              <Card title="Recent ingestion" action={<Link href="/data-sources" className="text-xs font-semibold text-accent hover:underline">All</Link>}>
                {s.recent_jobs.length === 0 ? <Empty>No documents yet.</Empty> : (
                  <ul className="space-y-1.5 text-sm">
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
                  <ul className="space-y-2 text-sm">
                    {s.recent_questions.map((q) => (
                      <li key={q.id}>
                        <Link href={`/investigator?q=${q.id}`} className="line-clamp-2 text-ink-2 hover:text-accent">{q.question}</Link>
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

function BenchSummary({ m, r }: { m: any; r: any }) {
  const pct = (x: number | null | undefined) => (x == null ? "–" : `${(x * 100).toFixed(1)}%`);
  const rv = r?.systems?.vector_rag, rg = r?.systems?.graph_rag;
  const retrieval = rv && rg ? (
    <div>
      <div className="text-xs text-ink-2">Gold evidence-page recall@{r.top_k}, all {r.n_questions} questions, retrieval only (no LLM)</div>
      <div className="mt-2 space-y-2">
        {[{ k: "Graph RAG", v: rg.evidence_page_recall_at_k, c: "bg-series-2" }, { k: "Vector RAG", v: rv.evidence_page_recall_at_k, c: "bg-series-1" }].map((x) => (
          <div key={x.k}>
            <div className="flex justify-between text-xs"><span className="font-medium text-ink">{x.k}</span><b className="tabular text-ink">{pct(x.v)}</b></div>
            <div className="mt-1 h-2 rounded-full bg-panel-2"><div className={`h-2 rounded-full ${x.c}`} style={{ width: `${(x.v || 0) * 100}%` }} /></div>
          </div>
        ))}
      </div>
    </div>
  ) : null;
  const v = m?.systems?.vector_rag, g = m?.systems?.graph_rag;
  if (!v || !g) return retrieval ? <div className="space-y-2 text-sm">{retrieval}<div className="text-xs text-ink-3">Answer accuracy appears here after <code className="text-accent">make eval</code>.</div></div> : <Empty>Incomplete run.</Empty>;
  return (
    <div className="space-y-3 text-sm">
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-xl bg-panel-2 p-3"><div className="flex items-center gap-1.5 text-xs text-ink-2"><span className="size-2 rounded-sm bg-series-1" />Vector RAG accuracy</div><div className="tabular mt-1 text-2xl font-bold">{pct(v.accuracy)}</div></div>
        <div className="rounded-xl bg-brand/15 p-3"><div className="flex items-center gap-1.5 text-xs text-ink-2"><span className="size-2 rounded-sm bg-series-2" />Graph RAG accuracy</div><div className="tabular mt-1 text-2xl font-bold">{pct(g.accuracy)}</div></div>
      </div>
      <div className="text-xs text-ink-2">n = {m.n_questions} questions{m.subset ? " (stratified subset)" : ""} · same LLM ({m.config?.answer_llm?.model}) · same documents · run {m.run_id}</div>
      {retrieval}
    </div>
  );
}

function Hero({ s }: { s: Stats }) {
  const sev = s.risk_by_severity;
  return (
    <section className="relative overflow-hidden rounded-2xl bg-night p-6 text-white shadow-card lg:col-span-2">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[#9aa0a8]">Risk leads to review</div>
          <div className="tabular mt-2 text-5xl font-extrabold tracking-tight">{s.risk_indicators}</div>
          <div className="mt-1 text-sm text-[#b4b9c0]">across {s.companies} companies and {s.people} people in the knowledge graph</div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link href="/investigator" className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-white/25 px-4 text-xs font-bold uppercase tracking-wider transition-colors hover:border-brand hover:text-brand"><Bot className="size-4" /> Ask the investigator</Link>
            <Link href="/graph" className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-white/25 px-4 text-xs font-bold uppercase tracking-wider transition-colors hover:border-brand hover:text-brand"><Network className="size-4" /> Open graph</Link>
          </div>
        </div>
        <div className="w-full max-w-[260px] rounded-2xl bg-brand p-4 text-ink shadow-lg sm:w-[260px]">
          <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider"><span>HydraDB graph</span><Network className="size-4" /></div>
          <div className="tabular mt-6 text-3xl font-extrabold">{s.entities.toLocaleString()}</div>
          <div className="text-xs font-semibold">entities · {s.relations.toLocaleString()} relationships</div>
          <div className="mt-4 text-[11px] font-medium">{s.documents_processed} documents extracted by SelfGraph</div>
        </div>
      </div>
      <div className="mt-6 grid grid-cols-3 gap-3 border-t border-white/10 pt-4">
        {([["high", "High severity", AlertOctagon], ["medium", "Medium", AlertTriangle], ["low", "Low", Info]] as const).map(([k, label, Icon]) => (
          <a key={k} href="#risks" className="rounded-xl px-2 py-1 transition-colors hover:bg-night-2">
            <div className="flex items-center gap-1.5 text-xs text-[#b4b9c0]"><Icon className="size-3.5" style={{ color: k === "high" ? "#ff6b6b" : k === "medium" ? "#f18a59" : "#fbb315" }} />{label}</div>
            <div className="tabular mt-0.5 text-xl font-bold">{sev[k] || 0}</div>
          </a>
        ))}
      </div>
    </section>
  );
}
