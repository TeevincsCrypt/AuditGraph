"use client";
import { Bot, Download, Plus, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { EntityPicker } from "@/components/entity-picker";
import { ReadOnlyNotice, useWorkspaceInfo } from "@/components/workspace";
import { TypeIcon } from "@/components/entity-style";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, PageHeader, Select, Textarea } from "@/components/ui";
import { api, download, post, type Answer, type Entity, type Investigation, type Job } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtTs } from "@/lib/utils";

const STATUS = ["open", "in_review", "escalated", "closed"];
const tone = (s: string) => (s === "escalated" ? "bad" : s === "closed" ? "neutral" : s === "in_review" ? "warn" : "accent") as any;

export default function Page() {
  return <Suspense fallback={<Loading />}><Investigations /></Suspense>;
}

function Investigations() {
  const params = useSearchParams();
  const router = useRouter();
  const id = params.get("id");
  const list = useApi<Investigation[]>("/api/investigations");
  const ws = useWorkspaceInfo();
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function create() {
    setBusy(true); setErr(null);
    try { const inv = await post<Investigation>("/api/investigations", { name, description: desc }); setName(""); setDesc(""); await list.reload(); router.push(`/investigations?id=${inv.id}`); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Investigations" description="Case files that group the entities under review, uploaded evidence, investigator answers and analyst notes — exportable as a PDF report." />
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <div className="space-y-4">
          <Card title="New investigation">
            {ws.info && !ws.canWrite ? <ReadOnlyNotice what="Create investigations, add notes and attach evidence" /> : <div className="space-y-2">
              <Input placeholder="Name, e.g. Meridian related-party review" value={name} onChange={(e) => setName(e.target.value)} className="w-full" maxLength={120} />
              <Textarea rows={3} placeholder="Scope and objective" value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={4000} />
              <Button variant="primary" className="w-full" disabled={name.trim().length < 2} loading={busy} onClick={create}><Plus className="size-4" /> Create</Button>
              {err && <ErrorBox error={err} />}
            </div>}
          </Card>
          <Card title={`Cases (${list.data?.length ?? "…"})`}>
            {list.loading && <Loading />}
            {list.data?.length === 0 && <div className="text-xs text-ink-3">No investigations yet.</div>}
            <ul className="space-y-1">
              {(list.data || []).map((i) => (
                <li key={i.id}><button onClick={() => router.push(`/investigations?id=${i.id}`)} className={`flex w-full items-center justify-between gap-2 rounded px-2 py-1.5 text-left text-sm ${i.id === id ? "bg-accent/10 text-accent" : "hover:bg-panel-2"}`}>
                  <span className="truncate">{i.name}</span><Badge tone={tone(i.status)}>{i.status.replace("_", " ")}</Badge></button></li>
              ))}
            </ul>
          </Card>
        </div>
        {id ? <Detail id={id} onDeleted={() => { list.reload(); router.push("/investigations"); }} onChanged={list.reload} /> : <Empty>Select or create an investigation.</Empty>}
      </div>
    </div>
  );
}

type Full = Investigation & { notes: { id: string; body: string; created_at: number }[]; jobs: Job[]; questions: { id: string; question: string; response: Answer; created_at: number }[] };

function Detail({ id, onDeleted, onChanged }: { id: string; onDeleted: () => void; onChanged: () => void }) {
  const d = useApi<Full>(`/api/investigations/${id}`);
  const ents = useApi<Entity[]>("/api/entities?limit=1000");
  const [note, setNote] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function patch(body: Record<string, unknown>) {
    setErr(null);
    try { await api(`/api/investigations/${id}`, { method: "PATCH", body: JSON.stringify(body) }); await d.reload(); onChanged(); } catch (e) { setErr((e as Error).message); }
  }
  async function addNote() {
    setBusy("note");
    try { await post(`/api/investigations/${id}/notes`, { body: note }); setNote(""); d.reload(); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  async function del() {
    if (!confirm("Delete this investigation and its notes? Graph data is not affected.")) return;
    try { await api(`/api/investigations/${id}`, { method: "DELETE" }); onDeleted(); } catch (e) { setErr((e as Error).message); }
  }
  async function pdf() {
    setBusy("pdf");
    try { await download(`/api/investigations/${id}/report.pdf`, `auditgraph-${id}.pdf`); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }

  if (d.loading && !d.data) return <Loading />;
  if (d.error) return <ErrorBox error={d.error} onRetry={d.reload} />;
  if (!d.data) return null;
  const inv = d.data;
  const byId = Object.fromEntries((ents.data || []).map((e) => [e.id, e]));
  return (
    <div className="space-y-4">
      {err && <ErrorBox error={err} />}
      <Card title={<span className="text-base">{inv.name}</span>} subtitle={`Created ${fmtTs(inv.created_at)} · updated ${fmtTs(inv.updated_at)}`}
        action={<div className="flex gap-2">
          <Select value={inv.status} onChange={(e) => patch({ status: e.target.value })} className="h-7 text-xs">{STATUS.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select>
          <Button size="sm" loading={busy === "pdf"} onClick={pdf}><Download className="size-3.5" /> PDF report</Button>
          <Button size="sm" variant="danger" onClick={del}><Trash2 className="size-3.5" /></Button></div>}>
        <p className="whitespace-pre-wrap text-sm text-ink-2">{inv.description || "No description."}</p>
      </Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title={`Entities under review (${inv.entities.length})`}>
          <EntityPicker entities={ents.data || []} value={null} onChange={(eid) => eid && !inv.entities.includes(eid) && patch({ entities: [...inv.entities, eid] })} placeholder="Add an entity…" />
          <ul className="mt-2 space-y-1">
            {inv.entities.map((eid) => (
              <li key={eid} className="flex items-center gap-2 text-sm">
                <TypeIcon type={byId[eid]?.type || ""} /><Link href={`/graph?focus=${encodeURIComponent(eid)}`} className="hover:text-accent">{byId[eid]?.name || eid}</Link>
                <button className="ml-auto text-xs text-ink-3 hover:text-critical-ink" onClick={() => patch({ entities: inv.entities.filter((x) => x !== eid) })}>remove</button>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11px] text-ink-3">The PDF report includes risk leads that involve these entities.</p>
        </Card>
        <Card title={`Analyst notes (${inv.notes.length})`}>
          <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note…" maxLength={4000} />
          <Button size="sm" className="mt-2" disabled={!note.trim()} loading={busy === "note"} onClick={addNote}>Add note</Button>
          <ul className="mt-3 space-y-2">{inv.notes.map((n) => <li key={n.id} className="rounded border border-line p-2 text-sm"><div className="whitespace-pre-wrap text-ink-2">{n.body}</div><div className="mt-1 text-[10px] text-ink-3">{fmtTs(n.created_at)}</div></li>)}</ul>
        </Card>
      </div>
      <Card title={`Investigator questions (${inv.questions.length})`} action={<Link href={`/investigator?investigation=${id}`} className="flex items-center gap-1 text-xs text-accent hover:underline"><Bot className="size-3.5" /> Ask</Link>}>
        {inv.questions.length === 0 ? <div className="text-xs text-ink-3">No questions saved to this case yet.</div> : (
          <ul className="space-y-2">{inv.questions.map((q) => <li key={q.id} className="rounded border border-line p-2"><Link href={`/investigator?q=${q.id}`} className="text-sm hover:text-accent">{q.question}</Link><p className="mt-1 line-clamp-2 text-xs text-ink-2">{q.response.direct_answer}</p></li>)}</ul>
        )}
      </Card>
      <Card title={`Evidence uploaded to this case (${inv.jobs.length})`} action={<Link href="/data-sources" className="flex items-center gap-1 text-xs text-accent hover:underline"><Upload className="size-3.5" /> Upload</Link>}>
        {inv.jobs.length === 0 ? <div className="text-xs text-ink-3">No documents attached.</div> : (
          <ul className="space-y-1 text-sm">{inv.jobs.map((j) => <li key={j.id} className="flex justify-between"><span>{j.filename}</span><Badge tone={j.status === "completed" ? "good" : j.status === "failed" ? "bad" : "accent"}>{j.status}</Badge></li>)}</ul>
        )}
      </Card>
    </div>
  );
}
