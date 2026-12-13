"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { CompareBars, Legend2 } from "@/components/charts";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const pct = (x: number | null | undefined) => (x == null ? "–" : `${(x * 100).toFixed(1)}%`);
const p1 = (x: number | null | undefined) => (x == null ? 0 : Math.round(x * 1000) / 10);

/** Live backend status for the landing hero: shows whether the demo API and HydraDB are reachable right now. */
export function LandingStatus() {
  const [state, setState] = useState<"checking" | "up" | "down">("checking");
  const [sg, setSg] = useState<string | null>(null);
  useEffect(() => {
    api<{ hydradb?: { connected: boolean }; selfgraph_version?: string }>("/api/health")
      .then((h) => { setState(h.hydradb?.connected ? "up" : "down"); setSg(h.selfgraph_version ?? null); })
      .catch(() => setState("down"));
  }, []);
  return (
    <div className="mt-6 flex items-center gap-2 text-xs text-ink-2">
      <span className={cn("size-2 rounded-full", state === "up" ? "bg-good" : state === "down" ? "bg-critical" : "bg-warning")} />
      {state === "checking" ? "Checking the live demo…" : state === "up" ? `Live demo online: HydraDB connected${sg ? ` · SelfGraph ${sg}` : ""}` : "Live demo API unreachable right now"}
    </div>
  );
}

type Sys = Record<string, any>;
type Bench = { available: boolean; metrics?: { run_id: string; n_questions: number; subset?: boolean; partial?: boolean; config?: any; systems: { vector_rag: Sys; graph_rag: Sys } } | null; retrieval?: { n_questions: number; top_k: number; embedding_model?: string; systems: { vector_rag: Sys; graph_rag: Sys } } | null };

/** Benchmark proof section. Every figure comes from /api/benchmark, which serves the committed results files. */
export function LandingProof() {
  const b = useApi<Bench>("/api/benchmark");
  if (b.loading) return <div className="mt-8 text-sm text-ink-2">Loading the latest results…</div>;
  if (b.error || !b.data?.available) return <div className="mt-8 rounded-2xl border border-line/70 bg-panel p-5 text-sm text-ink-2 shadow-card">Results are unavailable right now. The full tables are in BENCHMARK_RESULTS.md in the repository.</div>;
  const r = b.data.retrieval, m = b.data.metrics;
  const rv = r?.systems.vector_rag, rg = r?.systems.graph_rag;
  const mv = m?.systems?.vector_rag, mg = m?.systems?.graph_rag;
  return (
    <div className="mt-8 grid gap-4 lg:grid-cols-3">
      {rv && rg && (
        <div className="rounded-2xl border border-line/70 bg-panel p-5 shadow-card lg:col-span-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-base font-bold text-ink">Retrieval quality, all {r!.n_questions} questions</h3>
            <span className="text-xs text-ink-3">top-{r!.top_k} · {r!.embedding_model} · no LLM involved</span>
          </div>
          <div className="mt-3"><Legend2 /></div>
          <div className="mt-2">
            <CompareBars unit="%" data={[
              { label: "Right document", vector: p1(rv.doc_hit_rate), graph: p1(rg.doc_hit_rate) },
              { label: "Doc precision", vector: p1(rv.doc_precision_at_k), graph: p1(rg.doc_precision_at_k) },
              { label: "Gold-page recall", vector: p1(rv.evidence_page_recall_at_k), graph: p1(rg.evidence_page_recall_at_k) },
            ]} />
          </div>
          <table className="mt-3 w-full text-left text-sm">
            <caption className="sr-only">Retrieval metrics, vector RAG vs graph RAG</caption>
            <thead><tr className="border-b border-line text-[11px] uppercase tracking-wide text-ink-3"><th className="py-1.5 font-semibold">Metric</th><th className="py-1.5 font-semibold">Vector RAG</th><th className="py-1.5 font-semibold">Graph RAG</th></tr></thead>
            <tbody className="divide-y divide-line">
              <tr><td className="py-1.5 text-ink-2">Retrieved the right filing</td><td className="tabular">{pct(rv.doc_hit_rate)}</td><td className="tabular font-semibold">{pct(rg.doc_hit_rate)}</td></tr>
              <tr><td className="py-1.5 text-ink-2">Retrieved chunks from the right filing</td><td className="tabular">{pct(rv.doc_precision_at_k)}</td><td className="tabular font-semibold">{pct(rg.doc_precision_at_k)}</td></tr>
              <tr><td className="py-1.5 text-ink-2">Gold evidence pages found</td><td className="tabular">{pct(rv.evidence_page_recall_at_k)}</td><td className="tabular font-semibold">{pct(rg.evidence_page_recall_at_k)}</td></tr>
              <tr><td className="py-1.5 text-ink-2">Mean retrieval time</td><td className="tabular">{rv.retrieval_seconds_mean?.toFixed(3)} s</td><td className="tabular">{rg.retrieval_seconds_mean?.toFixed(3)} s</td></tr>
            </tbody>
          </table>
        </div>
      )}
      <div className="flex flex-col gap-4">
        <div className="rounded-2xl bg-night p-5 text-white shadow-card">
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#9aa0a8]">Answer accuracy (LLM judge)</div>
          {mv && mg ? (
            <>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div><div className="text-xs text-[#b4b9c0]">Vector RAG</div><div className="tabular text-3xl font-extrabold">{pct(mv.accuracy)}</div></div>
                <div><div className="text-xs text-[#b4b9c0]">Graph RAG</div><div className="tabular text-3xl font-extrabold text-brand">{pct(mg.accuracy)}</div></div>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-[#b4b9c0]">
                n = {m!.n_questions}{m!.partial ? " (partial run)" : m!.subset ? " (stratified subset)" : ""} · same answer model ({m!.config?.answer_llm?.model}) for both systems · run {m!.run_id}
              </p>
            </>
          ) : (
            <p className="mt-3 text-sm leading-relaxed text-[#b4b9c0]">The full answer-accuracy run is in progress on the free-tier LLM quota. It will appear here once it is committed.</p>
          )}
        </div>
        <div className="rounded-2xl border border-line/70 bg-panel p-5 text-sm text-ink-2 shadow-card">
          <p>Same 84 filings, same chunks, same embedding model, same top-k and the same answer model for both systems. Vector RAG is not weakened.</p>
          <Link href="/benchmarks" className="mt-3 inline-block text-xs font-bold uppercase tracking-wider text-accent hover:underline">Full methodology and per-question results</Link>
        </div>
      </div>
    </div>
  );
}
