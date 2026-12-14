"use client";
import { Bot, Clock, FileText, GitBranch, Lightbulb, Send, ShieldCheck } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { TypeIcon } from "@/components/entity-style";
import { EvidenceList } from "@/components/evidence";
import { GraphCanvas } from "@/components/graph-canvas";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, PageHeader, Select, Textarea } from "@/components/ui";
import { post, type Answer, type Investigation } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, fmtTs, propsText, relLabel } from "@/lib/utils";

const EXAMPLES = [
  "Find companies connected to Meridian Holdings through shared directors or ownership.",
  "Who ultimately controls Greyline Nominees and what other companies are they connected to?",
  "Did Greyline Nominees' reported stake in Meridian Holdings change between filings?",
  "Trace the movement of funds that left Meridian Treasury Services.",
  "Who was Meridian Holdings' auditor and CFO on 2024-06-30 compared with today?",
];

export default function Page() {
  return <Suspense fallback={<Loading />}><Investigator /></Suspense>;
}

function Investigator() {
  const params = useSearchParams();
  const [q, setQ] = useState("");
  const [asOf, setAsOf] = useState("");
  const [inv, setInv] = useState<string>(params.get("investigation") || "");
  const [ans, setAns] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const history = useApi<{ id: string; question: string; response: Answer; created_at: number }[]>("/api/questions?limit=20");
  const invs = useApi<Investigation[]>("/api/investigations");

  useEffect(() => {
    const id = params.get("q");
    if (id && history.data) {
      const h = history.data.find((x) => x.id === id);
      if (h) { setAns({ ...h.response, id: h.id }); setQ(h.question); }
    }
  }, [params, history.data]);

  async function ask(question = q) {
    if (question.trim().length < 3) return;
    setQ(question); setBusy(true); setErr(null); setAns(null);
    try {
      const r = await post<Answer>("/api/investigate", { question, as_of: asOf || null, investigation_id: inv || null });
      setAns(r); history.reload();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader title="AI Investigator" description="Ask in plain English. The investigator links your question to graph entities, traverses HydraDB through SelfGraph, gathers source evidence, then asks the LLM to answer only from that evidence — every claim cites a graph fact [F#], path [P#] or source passage [S#]." />
      <div className="grid gap-4 xl:grid-cols-[1fr_300px]">
        <div className="space-y-4">
          <Card>
            <Textarea rows={3} value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Which companies share directors with Meridian Holdings?"
              onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) ask(); }} maxLength={1000} />
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <label className="text-xs text-ink-2">As of</label>
              <Input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="h-8 w-40" />
              <label className="ml-2 text-xs text-ink-2">Save to</label>
              <Select value={inv} onChange={(e) => setInv(e.target.value)} className="h-8">
                <option value="">— no investigation —</option>
                {(invs.data || []).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
              </Select>
              <Button variant="primary" className="ml-auto" loading={busy} disabled={q.trim().length < 3} onClick={() => ask()}><Send className="size-4" /> Investigate</Button>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {EXAMPLES.map((e) => <button key={e} onClick={() => ask(e)} disabled={busy} className="rounded-full border border-line-strong px-2.5 py-1 text-left text-[11px] text-ink-2 hover:border-accent hover:text-accent disabled:opacity-50">{e}</button>)}
            </div>
          </Card>
          {err && <ErrorBox error={err} />}
          {busy && <Card><Loading label="Interpreting → linking entities → traversing HydraDB → gathering evidence → answering…" /></Card>}
          {ans && <AnswerView a={ans} onAsk={ask} />}
        </div>
        <Card title="History" className="h-fit">
          {history.loading && <Loading />}
          {history.data?.length === 0 && <div className="text-xs text-ink-3">No questions yet.</div>}
          <ul className="space-y-2">
            {(history.data || []).map((h) => (
              <li key={h.id}>
                <button onClick={() => { setAns({ ...h.response, id: h.id }); setQ(h.question); }} className="text-left text-xs text-ink-2 hover:text-accent">{h.question}</button>
                <div className="text-[10px] text-ink-3">{fmtTs(h.created_at)}</div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function Cite({ id }: { id: string }) {
  const tone = id.startsWith("P") ? "accent" : id.startsWith("F") ? "neutral" : "good";
  return <a href={`#cite-${id}`}><Badge tone={tone as any} className="mx-0.5 font-mono">{id}</Badge></a>;
}

function withCites(text: string) {
  const parts = text.split(/(\[[FPS]\d+\])/g);
  return parts.map((p, i) => { const m = p.match(/^\[([FPS]\d+)\]$/); return m ? <Cite key={i} id={m[1]} /> : <span key={i}>{p}</span>; });
}

function AnswerView({ a, onAsk }: { a: Answer; onAsk: (q: string) => void }) {
  const hlN = useMemo(() => new Set(a.paths.flatMap((p) => [p.from, ...p.steps.map((s) => s.entity)])), [a]);
  const hlE = useMemo(() => new Set(a.paths.flatMap((p) => p.steps.map((s) => s.relation_id))), [a]);
  const conf = a.confidence?.toLowerCase();
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-1.5"><Bot className="size-4 text-accent" /> Answer</span>}
        action={<div className="flex items-center gap-2"><Badge tone={conf === "high" ? "good" : conf === "medium" ? "warn" : "bad"}><ShieldCheck className="size-3" /> confidence: {a.confidence}</Badge>
          {a.as_of && <Badge>as of {a.as_of}</Badge>}</div>}>
        {a.insufficient_evidence && <div className="mb-2 rounded border border-warning/40 bg-warning/15 px-2 py-1 text-xs text-warning-ink">Insufficient evidence in the graph to answer this question.</div>}
        <p className="text-sm leading-relaxed text-ink">{withCites(a.direct_answer || "")}</p>
        {a.key_findings.length > 0 && (
          <ul className="mt-3 space-y-1.5">
            {a.key_findings.map((k: any, i) => (
              <li key={i} className="flex gap-2 text-sm text-ink-2">
                <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-accent" />
                <span>{k.finding} {(k.citations || []).map((c: string) => <Cite key={c} id={c} />)} {k.basis && <span className="text-[10px] text-ink-3">({k.basis})</span>}</span>
              </li>
            ))}
          </ul>
        )}
        {a.historical_context && <div className="mt-3 rounded-md border border-line bg-panel-2 p-2.5 text-sm text-ink-2"><Clock className="mr-1 inline size-3.5 text-accent" /><b className="text-ink">Historical context: </b>{withCites(a.historical_context)}</div>}
        <div className="mt-3 text-xs text-ink-2"><b className="text-ink">Why this confidence:</b> {a.confidence_reason}</div>
        {a.limitations?.length > 0 && <div className="mt-2 text-xs text-ink-2"><b className="text-ink">Limitations:</b><ul className="ml-4 list-disc">{a.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></div>}
        {a.invalid_citations_removed?.length > 0 && <div className="mt-2 text-[11px] text-warning-ink">Removed {a.invalid_citations_removed.length} citation(s) that did not match retrieved evidence: {a.invalid_citations_removed.join(", ")}</div>}
        {a.follow_up_questions?.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5"><Lightbulb className="size-4 text-accent" />
            {a.follow_up_questions.map((f) => <button key={f} onClick={() => onAsk(f)} className="rounded-full border border-line-strong px-2.5 py-0.5 text-[11px] text-ink-2 hover:border-accent hover:text-accent">{f}</button>)}
          </div>
        )}
        <div className="mt-3 border-t border-line pt-2 text-[10px] text-ink-3 tabular">
          Model {a.model} · {Object.entries(a.timings || {}).map(([k, v]) => `${k.replace("_s", "")} ${v}s`).join(" · ")} · tokens {a.usage?.prompt_tokens} in / {a.usage?.completion_tokens} out
        </div>
      </Card>

      <Card title="Entities matched" subtitle="How the question was linked to graph entities">
        <div className="flex flex-wrap gap-2">
          {a.entities.length === 0 && <span className="text-xs text-ink-3">No entities matched.</span>}
          {a.entities.map((e) => <span key={e.id} className="flex items-center gap-1 rounded border border-line px-2 py-1 text-xs"><TypeIcon type={e.type} />{e.name}<span className="text-ink-3">← “{e.matched}” · {e.how}</span></span>)}
        </div>
        <div className="mt-2 text-[11px] text-ink-3">Interpreted intent: {a.interpretation?.intent} · hops {a.interpretation?.hops} · relation focus {(a.interpretation?.relation_types || []).join(", ") || "any"}</div>
      </Card>

      {(a.retrieval?.filing_routes?.length ?? 0) > 0 && (
        <Card title={<span className="flex items-center gap-1.5"><FileText className="size-4 text-accent" /> Filing routing</span>}
          subtitle="The same graph routing that beats vector RAG on FinanceBench: Company → FILED → Filing in HydraDB, chosen by the period and document type in the question">
          <ul className="space-y-2 text-xs">
            {a.retrieval!.filing_routes!.map((r) => (
              <li key={r.company} className="rounded-md border border-line p-2">
                <b>{r.company_name || r.company}</b> <span className="text-ink-3">filed {r.filings_available.length} document(s){r.years.length ? ` · question asks about ${r.years.join(", ")}` : ""}</span>
                <div className="mt-1">→ routed to {r.filings_selected.map((f) => <Badge key={f} tone="accent" className="mr-1 font-mono">{f}</Badge>)}
                  <span className="text-ink-3">· {r.passages.length} passage(s) from it put first in Sources</span></div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title={<span className="flex items-center gap-1.5"><GitBranch className="size-4 text-accent" /> Graph paths ({a.paths.length})</span>} subtitle="Real traversals returned by SelfGraph over HydraDB">
        {a.paths.length === 0 ? <div className="text-xs text-ink-3">No multi-hop paths were needed or found.</div> : (
          <ol className="space-y-1.5">
            {a.paths.map((p) => (
              <li key={p.id} id={`cite-${p.id}`} className="flex flex-wrap items-center gap-1 text-xs">
                <Badge tone="accent" className="font-mono">{p.id}</Badge>
                {p.names.map((n, i) => <span key={i} className="flex items-center gap-1">{i > 0 && <span className="text-accent">{p.steps[i - 1].direction === "out" ? "→" : "←"} {relLabel(p.steps[i - 1].type)} {p.steps[i - 1].direction === "out" ? "→" : "←"}</span>}<b>{n}</b></span>)}
              </li>
            ))}
          </ol>
        )}
        {a.subgraph?.nodes?.length > 0 && <div className="mt-3"><GraphCanvas nodes={a.subgraph.nodes} edges={a.subgraph.edges} highlightNodes={hlN.size ? hlN : undefined} highlightEdges={hlE.size ? hlE : undefined} height={380} /></div>}
      </Card>

      <Card title={`Graph facts (${a.facts.length})`} subtitle="Relationships retrieved from HydraDB, with validity time and evidence">
        <ul className="space-y-2">
          {a.facts.map((f: any) => (
            <li key={f.fid} id={`cite-${f.fid}`} className="rounded-md border border-line p-2">
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <Badge className="font-mono">{f.fid}</Badge>
                <b>{f.from_name || f.from}</b><span className="text-accent">{relLabel(f.type)}</span><b>{f.to_name || f.to}</b>
                {propsText(f.properties) && <span className="text-ink-3">· {propsText(f.properties)}</span>}
                <span className="text-ink-3">· effective {fmtDate(f.event_time)}</span>
                {f.invalidated_at && <Badge tone="warn">superseded</Badge>}
                {f.properties?.status === "ended" && <Badge tone="warn">ended</Badge>}
              </div>
              {f.evidence?.length > 0 && <details className="mt-1"><summary className="cursor-pointer text-[11px] text-accent">Evidence ({f.evidence.length})</summary><div className="mt-1"><EvidenceList items={f.evidence} /></div></details>}
            </li>
          ))}
        </ul>
      </Card>

      <Card title={<span className="flex items-center gap-1.5"><FileText className="size-4 text-accent" /> Sources ({a.sources.length})</span>} subtitle="Passages and records given to the LLM — the only material it may cite">
        {a.sources.length === 0 ? <Empty>No source passages.</Empty> : (
          <ul className="space-y-2">
            {a.sources.map((s) => (
              <li key={s.sid} id={`cite-${s.sid}`} className="rounded-md border border-line p-2 text-xs">
                <div className="mb-1 flex items-center gap-1.5"><Badge tone="good" className="font-mono">{s.sid}</Badge><b>{s.source_id || "graph chunk"}</b>{s.routed && <Badge tone="accent">routed filing</Badge>}{s.chunk_id && <span className="truncate font-mono text-ink-3">{s.chunk_id}</span>}</div>
                <p className="whitespace-pre-wrap text-ink-2">{s.text}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
