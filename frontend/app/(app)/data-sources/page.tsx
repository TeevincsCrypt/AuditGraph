"use client";
import { CheckCircle2, Circle, Loader2, RefreshCw, Upload, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, PageHeader, Select } from "@/components/ui";
import { ReadOnlyNotice, useWorkspaceInfo } from "@/components/workspace";
import { post, type Investigation, type Job } from "@/lib/api";
import { useApi, usePoll } from "@/lib/hooks";
import { fmtTs } from "@/lib/utils";

const STAGES = ["uploaded", "validating", "extracting", "processing", "resolving_entities", "building_graph", "persisting", "completed"];
const LABEL: Record<string, string> = { uploaded: "Uploaded", validating: "Validating", extracting: "Extracting", processing: "Processing", resolving_entities: "Resolving entities", building_graph: "Building graph", persisting: "Persisting", completed: "Completed", failed: "Failed" };
const DONE = new Set(["completed", "failed"]);

export default function DataSources() {
  const jobs = useApi<Job[]>("/api/jobs");
  const invs = useApi<Investigation[]>("/api/investigations");
  const ws = useWorkspaceInfo();
  const lim = ws.info?.limits;
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [inv, setInv] = useState("");
  const [eventTime, setEventTime] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [demoMsg, setDemoMsg] = useState<string | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const active = (jobs.data || []).some((j) => !DONE.has(j.status));
  usePoll(jobs.reload, 2000, active);

  async function upload() {
    if (!file) return;
    setBusy(true); setErr(null);
    const fd = new FormData();
    fd.append("file", file);
    if (inv) fd.append("investigation_id", inv);
    if (eventTime) fd.append("event_time", eventTime);
    try { await post("/api/ingest", fd); setFile(null); if (fileRef.current) fileRef.current.value = ""; jobs.reload(); }
    catch (e) { setErr((e as Error).message); jobs.reload(); } finally { setBusy(false); }
  }

  async function demo(force: boolean) {
    if (force && !confirm("Drop the demo namespace in HydraDB and re-ingest all 8 fictional demo files? This takes a few minutes.")) return;
    setDemoBusy(true); setDemoMsg(null);
    try { const r = await post<{ status: string; reason?: string }>(`/api/demo/load${force ? "?force=true" : ""}`); setDemoMsg(r.status === "queued" ? "Demo ingestion queued." : r.reason || r.status); jobs.reload(); }
    catch (e) { setDemoMsg((e as Error).message); } finally { setDemoBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Data Sources" description="Upload filings and registers. Narrative documents (PDF, TXT) go through SelfGraph's LLM extraction with the AuditGraph financial ontology; structured registers (CSV, JSON) are mapped to typed facts directly. Everything is written to HydraDB with source evidence." />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Upload a document" subtitle={lim ? `PDF, TXT, MD, CSV or JSON · max ${lim.max_upload_mb} MB · ${lim.documents.used} of ${lim.documents.max} documents used`
          : "PDF, TXT, MD, CSV or JSON · max 15 MB"}>
          {ws.info && !ws.canWrite ? <ReadOnlyNotice what="Upload filings, registers and transaction exports" /> : <><div className="space-y-3">
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-line-strong px-3 py-6 text-center text-sm text-ink-2 hover:border-accent"
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); }}>
              <Upload className="mb-1 size-5 text-accent" />
              {file ? <span className="text-ink">{file.name} · {(file.size / 1024).toFixed(1)} KB</span> : "Drop a file or click to choose"}
              <input ref={fileRef} type="file" accept=".pdf,.txt,.md,.csv,.json" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </label>
            <div><label className="mb-1 block text-[11px] text-ink-2">Effective date of the document (optional — otherwise inferred)</label>
              <Input type="date" value={eventTime} onChange={(e) => setEventTime(e.target.value)} className="w-full" /></div>
            <div><label className="mb-1 block text-[11px] text-ink-2">Attach to investigation (optional)</label>
              <Select value={inv} onChange={(e) => setInv(e.target.value)} className="w-full"><option value="">—</option>{(invs.data || []).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</Select></div>
            <Button variant="primary" className="w-full" disabled={!file} loading={busy} onClick={upload}>Ingest into HydraDB</Button>
            {err && <ErrorBox error={err} />}
            {lim && <p className="text-[11px] leading-relaxed text-ink-3">Narrative documents are sent to Groq for LLM extraction (up to {lim.max_extract_chars.toLocaleString()} characters each).
              CSV and JSON registers are mapped to facts directly, with no LLM. Do not upload confidential or personal data to this hosted beta.</p>}
          </div>
          {ws.info?.demo && <div className="mt-5 border-t border-line pt-4">
            <div className="mb-2 text-xs text-ink-2">Fictional demo dataset (8 files: 4 narrative filings, 4 registers)</div>
            <div className="flex gap-2">
              <Button size="sm" loading={demoBusy} onClick={() => demo(false)}>Load demo</Button>
              <Button size="sm" variant="danger" loading={demoBusy} onClick={() => demo(true)}>Reset & reload demo</Button>
            </div>
            {demoMsg && <div className="mt-2 text-xs text-ink-2">{demoMsg}</div>}
          </div>}</>}
        </Card>
        <Card title="Processing history" className="lg:col-span-2" action={<Button size="sm" variant="ghost" onClick={jobs.reload}><RefreshCw className="size-3.5" /> Refresh</Button>}>
          {jobs.loading && !jobs.data && <Loading />}
          {jobs.error && <ErrorBox error={jobs.error} onRetry={jobs.reload} />}
          {jobs.data?.length === 0 && <Empty>No documents processed yet.</Empty>}
          <ul className="space-y-3">{(jobs.data || []).map((j) => <JobRow key={j.id} j={j} />)}</ul>
        </Card>
      </div>
    </div>
  );
}

function JobRow({ j }: { j: Job }) {
  const reached = new Set(j.stage_log.map((s) => s.stage));
  const failed = j.status === "failed";
  const r = j.result || {};
  const dur = j.updated_at && j.created_at ? (j.updated_at - j.created_at).toFixed(1) : null;
  return (
    <li className="rounded-md border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <b className="text-sm">{j.filename}</b>
        <Badge>{j.kind}</Badge>
        <Badge tone={j.status === "completed" ? "good" : failed ? "bad" : "accent"}>{LABEL[j.status] || j.status}</Badge>
        <span className="ml-auto text-[11px] text-ink-3">{fmtTs(j.created_at)}{DONE.has(j.status) && dur ? ` · ${dur}s` : ""}</span>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1">
        {STAGES.map((s, i) => {
          const done = reached.has(s) || (j.status === "completed");
          const cur = j.status === s && !DONE.has(s);
          const skipped = !done && j.status === "completed";
          const Icon = cur ? Loader2 : done ? CheckCircle2 : Circle;
          return (
            <span key={s} className="flex items-center gap-1 text-[10px]">
              {i > 0 && <span className="h-px w-3 bg-line-strong" />}
              <Icon className={`size-3 ${cur ? "animate-spin text-accent" : done ? "text-good-ink" : skipped ? "text-ink-3" : "text-ink-3"}`} />
              <span className={cur ? "text-accent" : done ? "text-ink-2" : "text-ink-3"}>{LABEL[s]}</span>
            </span>
          );
        })}
        {failed && <span className="flex items-center gap-1 text-[10px] text-critical-ink"><XCircle className="size-3" /> Failed</span>}
      </div>
      {failed && j.error && <div className="mt-2 break-words text-xs text-critical-ink">{j.error}</div>}
      {j.status === "completed" && (
        <div className="mt-2 text-xs text-ink-2">
          {r.mode === "llm_extraction" ? "LLM extraction" : "Structured mapping"} · {r.entities ?? 0} entities · {r.relations ?? 0} relationships
          {r.superseded ? ` · ${r.superseded} superseded` : ""}{r.event_time ? ` · effective ${String(r.event_time).slice(0, 10)}` : ""}
          {r.warnings?.length > 0 && <details className="mt-1"><summary className="cursor-pointer text-warning-ink">{r.warnings.length} extraction warning(s)</summary>
            <ul className="ml-4 mt-1 list-disc text-[11px] text-ink-3">{r.warnings.slice(0, 12).map((w: string, i: number) => <li key={i}>{w}</li>)}</ul></details>}
        </div>
      )}
      {!DONE.has(j.status) && j.stage_log.length > 0 && j.stage_log[j.stage_log.length - 1].detail && <div className="mt-1 text-[11px] text-ink-3">{j.stage_log[j.stage_log.length - 1].detail}</div>}
    </li>
  );
}
