"use client";
import { GitCompare } from "lucide-react";
import { useMemo, useState } from "react";
import { EntityPicker } from "@/components/entity-picker";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, PageHeader, Select, SyntheticBanner } from "@/components/ui";
import { api, type Entity, type Relation } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, propsText, relLabel } from "@/lib/utils";

type Ev = Relation & { when: string; kind: "asserted" | "superseded" | "ended" | "retired"; from_name: string; to_name: string };
type NamedRel = Relation & { from_name: string; to_name: string; changes?: Record<string, [unknown, unknown]> };
type Cmp = { date_a: string; date_b: string; added: NamedRel[]; removed: NamedRel[]; changed: NamedRel[]; unchanged: number };

const KIND_TONE: Record<string, "good" | "warn" | "bad" | "neutral"> = { asserted: "good", superseded: "warn", ended: "bad", retired: "neutral" };

export default function TimelinePage() {
  const [ent, setEnt] = useState<string | null>(null);
  const [kind, setKind] = useState("");
  const [rtype, setRtype] = useState("");
  const all = useApi<Entity[]>("/api/entities?limit=1000");
  const tl = useApi<{ events: Ev[] }>(`/api/timeline${ent ? `?entity_id=${encodeURIComponent(ent)}` : ""}`);
  const health = useApi<{ demo_data: boolean }>("/api/health");
  const [a, setA] = useState("2024-06-30");
  const [b, setB] = useState(new Date().toISOString().slice(0, 10));
  const [cmp, setCmp] = useState<Cmp | null>(null);
  const [cmpErr, setCmpErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const types = useMemo(() => Array.from(new Set((tl.data?.events || []).map((e) => e.type))).sort(), [tl.data]);
  const events = useMemo(() => (tl.data?.events || []).filter((e) => (!kind || e.kind === kind) && (!rtype || e.type === rtype)), [tl.data, kind, rtype]);
  const byYear = useMemo(() => {
    const m = new Map<string, Ev[]>();
    for (const e of events) { const y = (e.when || "").slice(0, 4) || "undated"; m.set(y, [...(m.get(y) || []), e]); }
    return Array.from(m.entries()).sort((x, y) => (x[0] === "undated" ? 1 : y[0] === "undated" ? -1 : y[0].localeCompare(x[0])));
  }, [events]);

  async function compare() {
    setBusy(true); setCmpErr(null);
    try { setCmp(await api<Cmp>(`/api/compare?date_a=${a}&date_b=${b}${ent ? `&entity_id=${encodeURIComponent(ent)}` : ""}`)); }
    catch (e) { setCmpErr((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Timeline" description="Every relationship version SelfGraph has stored in HydraDB, ordered by effective date — including superseded and ended facts. Compare the graph as it stood on two dates." />
      {health.data?.demo_data && <SyntheticBanner />}
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <div className="w-72"><label className="mb-1 block text-[11px] text-ink-2">Entity</label><EntityPicker entities={all.data || []} value={ent} onChange={setEnt} placeholder="All entities" /></div>
        <div><label className="mb-1 block text-[11px] text-ink-2">Event kind</label><Select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All</option><option value="asserted">Asserted</option><option value="superseded">Superseded</option><option value="ended">Ended</option><option value="retired">Retired</option></Select></div>
        <div><label className="mb-1 block text-[11px] text-ink-2">Relationship</label><Select value={rtype} onChange={(e) => setRtype(e.target.value)}><option value="">All</option>{types.map((t) => <option key={t} value={t}>{relLabel(t)}</option>)}</Select></div>
      </div>
      <div className="grid gap-4 xl:grid-cols-[1fr_420px]">
        <Card title={`Events (${events.length})`}>
          {tl.loading && !tl.data && <Loading label="Reading relation versions from HydraDB…" />}
          {tl.error && <ErrorBox error={tl.error} onRetry={tl.reload} />}
          {tl.data && events.length === 0 && <Empty>No events.</Empty>}
          <div className="space-y-5">
            {byYear.map(([y, evs]) => (
              <div key={y}>
                <div className="mb-2 text-xs font-semibold text-accent">{y}</div>
                <ol className="relative ml-1.5 space-y-2 border-l border-line pl-4">
                  {evs.map((e, i) => (
                    <li key={e.id + e.revision + e.kind + i} className="relative">
                      <span className="absolute -left-[21px] top-1.5 size-2 rounded-full border border-bg bg-line-strong" />
                      <div className="flex flex-wrap items-center gap-1.5 text-sm">
                        <span className="tabular text-xs text-ink-3">{e.when ? fmtDate(e.when) : "undated"}</span>
                        <Badge tone={KIND_TONE[e.kind]}>{e.kind}</Badge>
                        <b>{e.from_name}</b><span className="text-accent">{relLabel(e.type)}</span><b>{e.to_name}</b>
                        {propsText(e.properties) && <span className="text-xs text-ink-2">· {propsText(e.properties)}</span>}
                      </div>
                      <div className="text-[11px] text-ink-3">revision {e.revision} · {e.source_count} source(s)</div>
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><GitCompare className="size-4 text-accent" /> Compare two dates</span>} subtitle="SelfGraph as_of reads at each date" className="h-fit">
          <div className="flex items-end gap-2">
            <div><label className="mb-1 block text-[11px] text-ink-2">Date A</label><Input type="date" value={a} onChange={(e) => setA(e.target.value)} /></div>
            <div><label className="mb-1 block text-[11px] text-ink-2">Date B</label><Input type="date" value={b} onChange={(e) => setB(e.target.value)} /></div>
            <Button variant="primary" loading={busy} disabled={!a || !b} onClick={compare}>Compare</Button>
          </div>
          {cmpErr && <div className="mt-2"><ErrorBox error={cmpErr} /></div>}
          {cmp && (
            <div className="mt-4 space-y-3 text-sm">
              <div className="text-xs text-ink-2">{cmp.added.length} added · {cmp.removed.length} removed · {cmp.changed.length} changed · {cmp.unchanged} unchanged</div>
              <Diff title="Added by date B" tone="good" rows={cmp.added} />
              <Diff title="No longer valid at date B" tone="bad" rows={cmp.removed} />
              <Diff title="Changed" tone="warn" rows={cmp.changed} />
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function Diff({ title, rows, tone }: { title: string; rows: NamedRel[]; tone: "good" | "bad" | "warn" }) {
  if (!rows.length) return null;
  return (
    <div>
      <div className="mb-1"><Badge tone={tone}>{title} ({rows.length})</Badge></div>
      <ul className="space-y-1 text-xs">
        {rows.map((r) => (
          <li key={r.id} className="text-ink-2"><b className="text-ink">{r.from_name}</b> <span className="text-accent">{relLabel(r.type)}</span> <b className="text-ink">{r.to_name}</b>
            {r.changes ? <span> · {Object.entries(r.changes).map(([k, [x, y]]) => `${k}: ${x ?? "—"} → ${y ?? "—"}`).join(", ")}</span> : propsText(r.properties) && <span> · {propsText(r.properties)}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
