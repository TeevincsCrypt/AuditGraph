"use client";
import { ArrowRight, Building2, Network, Users } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { TypeIcon } from "@/components/entity-style";
import { Badge, Card, Empty, ErrorBox, Input, Loading, PageHeader, Severity, SyntheticBanner, Table } from "@/components/ui";
import type { Entity, Indicator, Relation } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate, propsText, relLabel } from "@/lib/utils";

type Rel = Relation & { from_name: string; to_name: string; active: boolean };
type Tree = { id: string; name: string; percentage?: number | null; children: Tree[] };
type Corp = { entity: Entity; relations: Rel[]; sources: string[]; people: Rel[]; risk_indicators: Indicator[]; disclaimer: string;
  structure: { owners: { id: string; name: string; percentage: number | null; type: string }[]; tree: Tree } };

export default function Page() {
  return <Suspense fallback={<Loading />}><Corporate /></Suspense>;
}

function Corporate() {
  const params = useSearchParams();
  const router = useRouter();
  const id = params.get("id");
  const companies = useApi<Entity[]>("/api/entities?type=Company&limit=1000");
  const health = useApi<{ demo_data: boolean }>("/api/health");
  const [q, setQ] = useState("");
  const list = useMemo(() => (companies.data || []).filter((c) => c.name.toLowerCase().includes(q.toLowerCase())).sort((a, b) => b.source_count - a.source_count || a.name.localeCompare(b.name)), [companies.data, q]);
  return (
    <div>
      <PageHeader title="Corporate Intelligence" description="Company profiles assembled from the graph: ownership structure, subsidiaries, board and officers (current and former), registered details, relationships and the risk leads that involve each company." />
      {health.data?.demo_data && <SyntheticBanner />}
      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <Card title={`Companies (${companies.data?.length ?? "…"})`} className="h-fit">
          <Input placeholder="Filter…" value={q} onChange={(e) => setQ(e.target.value)} className="mb-2 w-full" />
          {companies.loading && <Loading />}
          {companies.error && <ErrorBox error={companies.error} />}
          <ul className="max-h-[70vh] space-y-0.5 overflow-auto">
            {list.map((c) => (
              <li key={c.id}>
                <button onClick={() => router.push(`/corporate?id=${encodeURIComponent(c.id)}`)} className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm ${c.id === id ? "bg-accent/10 text-accent" : "text-ink-2 hover:bg-panel-2"}`}>
                  <Building2 className="size-3.5 shrink-0" /><span className="truncate">{c.name}</span><span className="ml-auto text-[10px] text-ink-3">{c.source_count} src</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        {id ? <Profile id={id} /> : <Empty>Select a company to see its profile.</Empty>}
      </div>
    </div>
  );
}

function TreeView({ t, depth = 0 }: { t: Tree; depth?: number }) {
  return (
    <div className={depth ? "ml-4 border-l border-line pl-3" : ""}>
      <div className="flex items-center gap-1.5 py-0.5 text-sm">
        <Building2 className="size-3.5 text-series-1" />
        <Link href={`/corporate?id=${encodeURIComponent(t.id)}`} className="hover:text-accent">{t.name}</Link>
        {t.percentage != null && <Badge>{t.percentage}%</Badge>}
      </div>
      {t.children.map((c) => <TreeView key={c.id} t={c} depth={depth + 1} />)}
    </div>
  );
}

function Profile({ id }: { id: string }) {
  const d = useApi<Corp>(`/api/corporate/${encodeURIComponent(id)}`);
  if (d.loading && !d.data) return <Loading />;
  if (d.error) return <ErrorBox error={d.error} onRetry={d.reload} />;
  if (!d.data) return null;
  const { entity: e, structure, people, relations, risk_indicators } = d.data;
  const other = relations.filter((r) => !people.includes(r));
  const current = people.filter((p) => p.active);
  const former = people.filter((p) => !p.active);
  return (
    <div className="space-y-4">
      <Card title={<span className="flex items-center gap-2 text-base"><TypeIcon type="Company" className="size-5" />{e.name}</span>} subtitle={e.id}
        action={<Link href={`/graph?focus=${encodeURIComponent(e.id)}`} className="flex items-center gap-1 text-xs text-accent hover:underline"><Network className="size-3.5" /> Open in graph</Link>}>
        <div className="grid gap-2 text-sm sm:grid-cols-3">
          {Object.entries(e.properties || {}).map(([k, v]) => <div key={k}><div className="text-[11px] text-ink-3">{k.replace(/_/g, " ")}</div><div>{String(v)}</div></div>)}
          {e.aliases.length > 0 && <div><div className="text-[11px] text-ink-3">aliases</div><div>{e.aliases.join(", ")}</div></div>}
          <div><div className="text-[11px] text-ink-3">sources</div><div className="text-xs">{d.data.sources.join(", ")}</div></div>
        </div>
      </Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Ownership structure" subtitle="Current owners and the OWNS tree below this company">
          <div className="mb-3">
            <div className="mb-1 text-xs text-ink-2">Owned by</div>
            {structure.owners.length === 0 ? <div className="text-xs text-ink-3">No recorded owners.</div> : structure.owners.map((o) => (
              <div key={o.id + o.type} className="flex items-center gap-1.5 text-sm"><ArrowRight className="size-3 text-ink-3" />{o.name} <Badge>{o.percentage != null ? `${o.percentage}%` : "—"}</Badge>{o.type === "BENEFICIAL_OWNER_OF" && <Badge tone="warn">beneficial</Badge>}</div>
            ))}
          </div>
          <div className="mb-1 text-xs text-ink-2">Holdings</div>
          {structure.tree.children.length ? <TreeView t={structure.tree} /> : <div className="text-xs text-ink-3">No subsidiaries or holdings recorded.</div>}
        </Card>
        <Card title={<span className="flex items-center gap-1.5"><Users className="size-4" /> Board & officers</span>}>
          <PeopleTable rows={current} />
          {former.length > 0 && <><div className="mb-1 mt-3 text-xs text-ink-2">Former / superseded</div><PeopleTable rows={former} muted /></>}
        </Card>
      </div>
      <Card title={`Risk leads involving ${e.name} (${risk_indicators.length})`} subtitle={d.data.disclaimer}>
        {risk_indicators.length === 0 ? <div className="text-sm text-ink-3">No rule matched.</div> : (
          <ul className="divide-y divide-line">{risk_indicators.map((i) => <li key={i.id} className="flex items-start gap-2 py-2"><Severity level={i.severity} /><div><div className="text-sm">{i.title}</div><div className="text-[11px] text-ink-3">{i.rule}</div></div></li>)}</ul>
        )}
      </Card>
      <Card title={`All relationships (${other.length})`}>
        <Table head={["Relationship", "Counterparty", "Details", "Effective", "Status"]}>
          {other.map((r) => (
            <tr key={r.id + r.revision} className={r.active ? "" : "text-ink-3"}>
              <td className="px-2 py-1.5 text-accent">{r.from === e.id ? "→ " : "← "}{relLabel(r.type)}</td>
              <td className="px-2 py-1.5">{r.from === e.id ? r.to_name : r.from_name}</td>
              <td className="px-2 py-1.5 text-xs text-ink-2">{propsText(r.properties)}</td>
              <td className="px-2 py-1.5 tabular text-xs">{fmtDate(r.event_time)}</td>
              <td className="px-2 py-1.5">{r.active ? <Badge tone="good">current</Badge> : <Badge tone="warn">{(r.properties as any)?.status === "ended" ? "ended" : "superseded"}</Badge>}</td>
            </tr>
          ))}
        </Table>
      </Card>
    </div>
  );
}

function PeopleTable({ rows, muted }: { rows: Rel[]; muted?: boolean }) {
  if (!rows.length) return <div className="text-xs text-ink-3">None recorded.</div>;
  return (
    <Table head={["Person / entity", "Role", "Details", "Since"]}>
      {rows.map((r) => (
        <tr key={r.id + r.revision} className={muted ? "text-ink-3" : ""}>
          <td className="px-2 py-1.5"><Link href={`/graph?focus=${encodeURIComponent(r.from)}`} className="hover:text-accent">{r.from_name}</Link></td>
          <td className="px-2 py-1.5 text-accent">{relLabel(r.type)}</td>
          <td className="px-2 py-1.5 text-xs text-ink-2">{propsText(r.properties)}</td>
          <td className="px-2 py-1.5 tabular text-xs">{fmtDate(r.event_time)}</td>
        </tr>
      ))}
    </Table>
  );
}
