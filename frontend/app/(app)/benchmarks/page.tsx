"use client";
import { CheckCircle2, XCircle } from "lucide-react";
import { useState } from "react";
import { CompareBars, Legend2 } from "@/components/charts";
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader, Table } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { titleCase } from "@/lib/utils";

type Sys = Record<string, any>;
type Bench = { available: boolean; message?: string; metrics?: any; retrieval?: any; results_md?: string;
  examples?: { id: string; question: string; gold: string; gold_doc: string; vector: any; graph: any }[] };

const pct = (v: number | null | undefined) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);
const r1 = (v: number) => Math.round(v * 1000) / 10;

export default function Benchmarks() {
  const b = useApi<Bench>("/api/benchmark");
  return (
    <div>
      <PageHeader title="Benchmarks" description="FinanceBench (open-source split, 150 questions over 84 real SEC filings, gold answers and evidence pages). AuditGraph's graph retrieval vs a vector-RAG baseline on the same text, same chunks, same embedder, same k, same answer LLM and the same judge. Every number below is read from the latest `make eval` run." />
      {b.loading && <Loading />}
      {b.error && <ErrorBox error={b.error} onRetry={b.reload} />}
      {b.data && !b.data.available && <Empty>{b.data.message}</Empty>}
      {b.data?.available && b.data.metrics && <Results b={b.data} />}
      {b.data?.available && b.data.retrieval && <div className="mt-4"><Retrieval r={b.data.retrieval} /></div>}
    </div>
  );
}

function Results({ b }: { b: Bench }) {
  const m = b.metrics;
  const v: Sys = m.systems.vector_rag, g: Sys = m.systems.graph_rag;
  const [showAll, setShowAll] = useState(false);
  if (!v || !g) return <Empty>The latest run does not contain both systems.</Empty>;
  const types = Array.from(new Set([...Object.keys(v.by_question_type || {}), ...Object.keys(g.by_question_type || {})]));
  const ex = (b.examples || []).filter((e) => showAll || e.vector.correct !== e.graph.correct);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-xs text-ink-2">
        <Badge tone="accent">run {m.run_id}</Badge><Badge>n = {m.n_questions}{m.subset ? " (stratified subset)" : ""}</Badge>
        <Badge>answer LLM: {m.config?.answer_llm?.model}</Badge><Badge>judge: {m.config?.judge_llm?.model}</Badge>
        <Badge>embedder: {m.config?.embedding_model}</Badge><Badge>top-k {m.config?.top_k}</Badge>
      </div>
      <Legend2 />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Answer accuracy" subtitle="LLM-judged vs gold answer (higher is better)" className="xl:col-span-2">
          <CompareBars format={(x) => `${x}%`} data={[
            { label: "Accuracy (judged)", vector: r1(v.accuracy), graph: r1(g.accuracy) },
            { label: "Numeric exact match", vector: r1(v.numeric_exact_accuracy ?? 0), graph: r1(g.numeric_exact_accuracy ?? 0) },
            { label: "Correct-filing hit@k", vector: r1(v.doc_hit_rate), graph: r1(g.doc_hit_rate) },
            { label: "Evidence-page recall@k", vector: r1(v.evidence_page_recall_at_k), graph: r1(g.evidence_page_recall_at_k) },
          ]} height={260} />
        </Card>
        <Card title="Paired comparison" subtitle="Same questions, both systems">
          {m.paired ? (
            <div className="space-y-1.5 text-sm">
              <Row k="Both correct" v={m.paired.both_correct} /><Row k="Only Graph RAG correct" v={m.paired.graph_only_correct} />
              <Row k="Only Vector RAG correct" v={m.paired.vector_only_correct} /><Row k="Both wrong" v={m.paired.both_wrong} />
              <Row k="McNemar exact p" v={m.paired.mcnemar_exact_p ?? "–"} />
              <p className="pt-2 text-[11px] text-ink-3">p &lt; 0.05 would indicate the accuracy difference is unlikely to be chance on this sample.</p>
            </div>
          ) : <div className="text-xs text-ink-3">Not available.</div>}
        </Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Cost per question (USD)" subtitle="Answer + query tokens × published per-token prices (judge excluded)">
          <CompareBars format={(x) => `$${x.toFixed(5)}`} data={[{ label: "Cost / question", vector: v.cost_per_question_usd, graph: g.cost_per_question_usd }]} height={200} />
        </Card>
        <Card title="Latency per question (seconds)" subtitle="Retrieval + generation; rate-limit queueing excluded">
          <CompareBars format={(x) => `${x.toFixed(2)}s`} data={[
            { label: "Mean", vector: v.latency_mean_s, graph: g.latency_mean_s },
            { label: "p50", vector: v.latency_p50_s, graph: g.latency_p50_s },
            { label: "p95", vector: v.latency_p95_s, graph: g.latency_p95_s },
            { label: "Retrieval mean", vector: v.retrieval_latency_mean_s, graph: g.retrieval_latency_mean_s },
          ]} height={200} />
        </Card>
      </div>
      <Card title="Full metrics table">
        <Table head={["Metric", "Vector RAG", "Graph RAG (AuditGraph)"]}>
          {[
            ["Questions", v.n, g.n], ["Judged", v.judged, g.judged], ["Errors", v.errors, g.errors],
            ["Accuracy", pct(v.accuracy), pct(g.accuracy)], ["Numeric exact", pct(v.numeric_exact_accuracy), pct(g.numeric_exact_accuracy)],
            ["Correct-filing hit@k", pct(v.doc_hit_rate), pct(g.doc_hit_rate)], ["Filing precision@k", pct(v.doc_precision_at_k), pct(g.doc_precision_at_k)],
            ["Evidence-page recall@k", pct(v.evidence_page_recall_at_k), pct(g.evidence_page_recall_at_k)],
            ["Cost / question", `$${v.cost_per_question_usd?.toFixed(5)}`, `$${g.cost_per_question_usd?.toFixed(5)}`],
            ["Latency mean / p95", `${v.latency_mean_s?.toFixed(2)}s / ${v.latency_p95_s?.toFixed(2)}s`, `${g.latency_mean_s?.toFixed(2)}s / ${g.latency_p95_s?.toFixed(2)}s`],
            ["Prompt tokens (mean)", Math.round(v.prompt_tokens_mean), Math.round(g.prompt_tokens_mean)],
            ...types.map((t) => [`Accuracy · ${titleCase(t)}`, `${pct(v.by_question_type?.[t]?.accuracy)} (n=${v.by_question_type?.[t]?.n ?? 0})`, `${pct(g.by_question_type?.[t]?.accuracy)} (n=${g.by_question_type?.[t]?.n ?? 0})`]),
          ].map((r) => <tr key={String(r[0])}><td className="px-2 py-1.5 text-ink-2">{r[0]}</td><td className="px-2 py-1.5 tabular">{r[1]}</td><td className="px-2 py-1.5 tabular">{r[2]}</td></tr>)}
        </Table>
      </Card>
      <Card title="Per-question examples" subtitle={showAll ? "All paired questions" : "Questions where the systems disagree"}
        action={<button onClick={() => setShowAll((s) => !s)} className="text-xs text-accent hover:underline">{showAll ? "Show disagreements only" : "Show all"}</button>}>
        {ex.length === 0 ? <div className="text-xs text-ink-3">None.</div> : (
          <ul className="space-y-3">
            {ex.slice(0, 60).map((e) => (
              <li key={e.id} className="rounded-md border border-line p-3">
                <div className="text-sm text-ink">{e.question}</div>
                <div className="mt-1 text-xs text-ink-2">Gold: <span className="text-ink">{e.gold}</span> · filing {e.gold_doc}</div>
                <div className="mt-2 grid gap-2 md:grid-cols-2">
                  {([["Vector RAG", e.vector], ["Graph RAG", e.graph]] as const).map(([n, s]) => (
                    <div key={n} className="rounded border border-line bg-panel-2 p-2 text-xs">
                      <div className="mb-1 flex items-center gap-1.5 font-medium">{s.correct ? <CheckCircle2 className="size-3.5 text-good-ink" /> : <XCircle className="size-3.5 text-critical-ink" />}{n} — {s.correct ? "correct" : "incorrect"}</div>
                      <div className="mb-1 text-[11px] text-ink-3">Retrieved from: {s.docs.join(", ")}</div>
                      <p className="line-clamp-6 whitespace-pre-wrap text-ink-2">{s.answer}</p>
                    </div>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Retrieval({ r }: { r: any }) {
  const v = r.systems?.vector_rag, g = r.systems?.graph_rag;
  if (!v || !g) return null;
  const types = Array.from(new Set([...Object.keys(v.page_recall_by_type || {}), ...Object.keys(g.page_recall_by_type || {})]));
  return (
    <Card title="Retrieval-only evaluation (all questions, zero LLM tokens)"
      subtitle={`n = ${r.n_questions} · top-k ${r.top_k}${r.embedding_model ? ` · ${r.embedding_model}` : ""} · generated ${r.generated_at ?? "–"} · rerun with make eval-retrieval`}>
      <Legend2 />
      <CompareBars format={(x) => `${x.toFixed(1)}%`} height={240} data={[
        { label: "Correct filing hit@k", vector: r1(v.doc_hit_rate), graph: r1(g.doc_hit_rate) },
        { label: "Filing precision@k", vector: r1(v.doc_precision_at_k), graph: r1(g.doc_precision_at_k) },
        { label: "Evidence-page recall@k", vector: r1(v.evidence_page_recall_at_k), graph: r1(g.evidence_page_recall_at_k) },
        { label: "Any gold page retrieved", vector: r1(v.any_gold_page_rate), graph: r1(g.any_gold_page_rate) },
      ]} />
      <Table head={["Evidence-page recall@k by question type", "Vector RAG", "Graph RAG (AuditGraph)"]}>
        {types.map((t) => <tr key={t}><td className="px-2 py-1.5 text-ink-2">{titleCase(t)}</td><td className="px-2 py-1.5 tabular">{pct(v.page_recall_by_type?.[t])}</td><td className="px-2 py-1.5 tabular">{pct(g.page_recall_by_type?.[t])}</td></tr>)}
        <tr><td className="px-2 py-1.5 text-ink-2">Mean retrieval time</td><td className="px-2 py-1.5 tabular">{v.retrieval_seconds_mean?.toFixed(3)}s</td><td className="px-2 py-1.5 tabular">{g.retrieval_seconds_mean?.toFixed(3)}s</td></tr>
        <tr><td className="px-2 py-1.5 text-ink-2">Fell back to vector path (no company linked)</td><td className="px-2 py-1.5 tabular">–</td><td className="px-2 py-1.5 tabular">{g.fallbacks}</td></tr>
      </Table>
      <p className="mt-2 text-xs text-ink-3">Retrieval quality only: answer accuracy, cost and latency come from the LLM run above when one exists.</p>
    </Card>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between border-b border-line pb-1"><span className="text-ink-2">{k}</span><b className="tabular">{v}</b></div>;
}
