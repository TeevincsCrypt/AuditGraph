"use client";
import { ArrowRight, Route } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { EntityPicker } from "@/components/entity-picker";
import { TypeIcon } from "@/components/entity-style";
import { EvidenceList } from "@/components/evidence";
import { GraphCanvas, TypeLegend } from "@/components/graph-canvas";
import { Badge, Button, Card, Empty, ErrorBox, Input, Loading, PageHeader, Select } from "@/components/ui";
import { api, type Entity, type Evidence, type Graph, type Relation } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, propsText, relLabel } from "@/lib/utils";

type PathRes = { found: boolean; start: Entity; end: Entity; steps: { relation: Relation; direction: string; entity: Entity; evidence: Evidence[] }[] };
type Detail = { entity: Entity; relations: (Relation & { from_name: string; to_name: string; active: boolean })[]; sources: string[] };

export default function GraphPage() {
  return <Suspense fallback={<Loading />}><GraphExplorer /></Suspense>;
}

function GraphExplorer() {
  const params = useSearchParams();
  const [asOf, setAsOf] = useState("");
  const [focus, setFocus] = useState<string | null>(params.get("focus"));
  const [depth, setDepth] = useState(2);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<string | null>(params.get("focus"));
  const [edgeSel, setEdgeSel] = useState<string | null>(null);
  const [pa, setPa] = useState<string | null>(null);
  const [pb, setPb] = useState<string | null>(null);
  const [path, setPath] = useState<PathRes | null>(null);
  const [pathErr, setPathErr] = useState<string | null>(null);
  const [pathBusy, setPathBusy] = useState(false);

  const q = asOf ? `as_of=${asOf}` : "";
  const graphUrl = focus ? `/api/entities/${encodeURIComponent(focus)}/subgraph?depth=${depth}${q ? "&" + q : ""}` : `/api/graph?limit=400${q ? "&" + q : ""}`;
  const g = useApi<Graph>(graphUrl);
  const all = useApi<Entity[]>("/api/entities?limit=1000");

  const types = useMemo(() => Array.from(new Set((g.data?.nodes || []).map((n) => n.type))).sort(), [g.data]);
  const nodes = useMemo(() => (g.data?.nodes || []).filter((n) => !hidden.has(n.type)), [g.data, hidden]);
  const edges = useMemo(() => { const ids = new Set(nodes.map((n) => n.id)); return (g.data?.edges || []).filter((e) => ids.has(e.from) && ids.has(e.to)); }, [nodes, g.data]);

  const hl = useMemo(() => {
    if (!path?.found) return { n: undefined, e: undefined };
    return { n: new Set([path.start.id, ...path.steps.map((s) => s.entity.id)]), e: new Set(path.steps.map((s) => s.relation.id)) };
  }, [path]);

  async function runPath() {
    if (!pa || !pb) return;
    setPathBusy(true); setPathErr(null); setPath(null);
    try {
      const r = await api<PathRes>(`/api/path?a=${encodeURIComponent(pa)}&b=${encodeURIComponent(pb)}&max_depth=4${q ? "&" + q : ""}`);
      setPath(r);
      if (r.found) setFocus(null);
    } catch (e) { setPathErr((e as Error).message); } finally { setPathBusy(false); }
  }

  return (
    <div>
      <PageHeader title="Graph Explorer" description="Live view of the HydraDB knowledge graph written by SelfGraph. Click an entity for its relationships and sources, an edge for its evidence. Paths are real graph traversals (SelfGraph find_path), never generated text." />
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="w-64"><label className="mb-1 block text-[11px] text-ink-2">Focus on entity</label>
          <EntityPicker entities={all.data || []} value={focus} onChange={(id) => { setFocus(id); setSelected(id); setPath(null); }} placeholder="Whole graph — search to focus" /></div>
        {focus && <div><label className="mb-1 block text-[11px] text-ink-2">Hops</label>
          <Select value={depth} onChange={(e) => setDepth(+e.target.value)}>{[1, 2, 3, 4].map((d) => <option key={d} value={d}>{d}</option>)}</Select></div>}
        <div><label className="mb-1 block text-[11px] text-ink-2">As of date (time travel)</label>
          <Input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="w-40" /></div>
        {asOf && <Button variant="ghost" size="sm" onClick={() => setAsOf("")}>Today</Button>}
        <div className="ml-auto flex flex-wrap gap-1">
          {types.map((t) => (
            <button key={t} onClick={() => setHidden((h) => { const n = new Set(h); if (n.has(t)) n.delete(t); else n.add(t); return n; })}
              className={`flex items-center gap-1 rounded border px-2 py-1 text-[11px] ${hidden.has(t) ? "border-line text-ink-3 line-through" : "border-line-strong text-ink-2"}`}>
              <TypeIcon type={t} className="size-3" />{t}
            </button>
          ))}
        </div>
      </div>
      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div>
          {g.error && <ErrorBox error={g.error} onRetry={g.reload} />}
          {g.loading && !g.data && <Loading label="Reading graph from HydraDB…" />}
          {g.data && (nodes.length ? (
            <GraphCanvas nodes={nodes} edges={edges} selectedId={selected} highlightNodes={hl.n} highlightEdges={hl.e}
              onNode={(id) => { setSelected(id); setEdgeSel(null); }} onEdge={(id) => { setEdgeSel(id); }} height="calc(100vh - 250px)" />
          ) : <Empty>No entities{asOf ? ` valid on ${asOf}` : ""}. Load data on the Data Sources page.</Empty>)}
          <div className="mt-2 flex justify-between gap-3"><TypeLegend types={types} />
            {g.data && <span className="text-[11px] text-ink-3 tabular">{nodes.length} entities · {edges.length} relationships</span>}</div>
        </div>
        <div className="space-y-4">
          <Card title={<span className="flex items-center gap-1.5"><Route className="size-4 text-accent" /> Multi-hop path discovery</span>}>
            <div className="space-y-2">
              <EntityPicker entities={all.data || []} value={pa} onChange={setPa} placeholder="From entity…" />
              <EntityPicker entities={all.data || []} value={pb} onChange={setPb} placeholder="To entity…" />
              <Button variant="primary" className="w-full" disabled={!pa || !pb} loading={pathBusy} onClick={runPath}>Find connection (≤ 4 hops)</Button>
            </div>
            {pathErr && <div className="mt-2"><ErrorBox error={pathErr} /></div>}
            {path && !path.found && <div className="mt-3 text-sm text-ink-2">No path within 4 hops{asOf ? ` as of ${asOf}` : ""}.</div>}
            {path?.found && <PathView path={path} onClear={() => setPath(null)} />}
          </Card>
          {edgeSel ? <EdgePanel id={edgeSel} rel={g.data?.edges.find((e) => e.id === edgeSel)} names={Object.fromEntries((g.data?.nodes || []).map((n) => [n.id, n.name]))} />
            : selected ? <NodePanel id={selected} onFocus={(id) => { setFocus(id); setPath(null); }} /> : (
              <Card title="Details"><div className="text-sm text-ink-2">Select an entity or relationship in the graph.</div></Card>
            )}
        </div>
      </div>
    </div>
  );
}

function PathView({ path, onClear }: { path: PathRes; onClear: () => void }) {
  let cur = path.start;
  return (
    <div className="mt-3 space-y-2">
      <div className="flex items-center justify-between"><Badge tone="accent">{path.steps.length}-hop path found</Badge><Button size="sm" variant="ghost" onClick={onClear}>Clear</Button></div>
      <ol className="space-y-2 text-sm">
        {path.steps.map((s, i) => {
          const from = cur; cur = s.entity;
          return (
            <li key={i} className="rounded-md border border-line p-2">
              <div className="flex flex-wrap items-center gap-1 text-xs">
                <b>{from.name}</b>
                <span className="text-accent">{s.direction === "out" ? "→" : "←"} {relLabel(s.relation.type)} {s.direction === "out" ? "→" : "←"}</span>
                <b>{s.entity.name}</b>
              </div>
              {propsText(s.relation.properties) && <div className="mt-0.5 text-[11px] text-ink-3">{propsText(s.relation.properties)}</div>}
              <div className="mt-1.5"><EvidenceList items={s.evidence} max={1} /></div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function NodePanel({ id, onFocus }: { id: string; onFocus: (id: string) => void }) {
  const d = useApi<Detail>(`/api/entities/${encodeURIComponent(id)}`);
  if (d.loading && !d.data) return <Card title="Entity"><Loading /></Card>;
  if (d.error) return <Card title="Entity"><ErrorBox error={d.error} /></Card>;
  if (!d.data) return null;
  const e = d.data.entity;
  const active = d.data.relations.filter((r) => r.active);
  const past = d.data.relations.filter((r) => !r.active);
  return (
    <Card title={<span className="flex items-center gap-1.5"><TypeIcon type={e.type} /> {e.name}</span>} subtitle={`${e.type} · ${e.id}`}
      action={<Button size="sm" onClick={() => onFocus(e.id)}>Focus</Button>}>
      {Object.keys(e.properties || {}).length > 0 && <div className="mb-3 text-xs text-ink-2">{propsText(e.properties)}</div>}
      {e.aliases.length > 0 && <div className="mb-3 text-xs text-ink-3">Also known as: {e.aliases.join(", ")}</div>}
      <div className="mb-1 text-xs font-medium text-ink-2">Current relationships ({active.length})</div>
      <RelList rels={active} self={e.id} />
      {past.length > 0 && <><div className="mb-1 mt-3 text-xs font-medium text-ink-2">Historical / superseded ({past.length})</div><RelList rels={past} self={e.id} /></>}
      <div className="mt-3 text-[11px] text-ink-3">Sources: {d.data.sources.join(", ") || "—"}</div>
      {e.type === "Company" && <Link href={`/corporate?id=${encodeURIComponent(e.id)}`} className="mt-2 inline-flex items-center gap-1 text-xs text-accent hover:underline">Corporate profile <ArrowRight className="size-3" /></Link>}
    </Card>
  );
}

function RelList({ rels, self }: { rels: (Relation & { from_name: string; to_name: string; active?: boolean })[]; self: string }) {
  return (
    <ul className="max-h-72 space-y-1 overflow-auto text-xs">
      {rels.map((r) => (
        <li key={r.id + (r.revision ?? "")} className={`rounded px-1.5 py-1 hover:bg-panel-2 ${r.active === false ? "text-ink-3" : "text-ink-2"}`}>
          {r.from === self ? <>→ <span className="text-accent">{relLabel(r.type)}</span> <b className="text-ink">{r.to_name}</b></> : <><b className="text-ink">{r.from_name}</b> <span className="text-accent">{relLabel(r.type)}</span> →</>}
          {propsText(r.properties) && <span className="text-ink-3"> · {propsText(r.properties)}</span>}
          {r.event_time && <span className="text-ink-3"> · {fmtDate(r.event_time)}</span>}
        </li>
      ))}
    </ul>
  );
}

function EdgePanel({ id, rel, names }: { id: string; rel?: Relation; names: Record<string, string> }) {
  const ev = useApi<Evidence[]>(`/api/relations/${encodeURIComponent(id)}/evidence`);
  return (
    <Card title="Relationship evidence" subtitle={rel ? `${names[rel.from] || rel.from} — ${relLabel(rel.type)} → ${names[rel.to] || rel.to}` : id}>
      {rel && <div className="mb-2 text-xs text-ink-2">{propsText(rel.properties)} {rel.event_time && <>· effective {fmtDate(rel.event_time)}</>} · revision {rel.revision}</div>}
      {ev.loading && <Loading />}
      {ev.error && <ErrorBox error={ev.error} />}
      {ev.data && <EvidenceList items={ev.data} />}
    </Card>
  );
}
