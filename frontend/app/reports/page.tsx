"use client";
import { Download, FileText } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { download, type Investigation } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtTs } from "@/lib/utils";

export default function Reports() {
  const invs = useApi<Investigation[]>("/api/investigations");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function get(path: string, file: string, key: string) {
    setBusy(key); setErr(null);
    try { await download(path, file); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  return (
    <div>
      <PageHeader title="Reports" description="PDF reports generated server-side from live graph data: coverage, entities, risk leads with their rules, investigator answers with graph paths and sources, and analyst notes. Reports on demo data are stamped as fictional." />
      {err && <div className="mb-3"><ErrorBox error={err} /></div>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Network risk overview" subtitle="Whole graph: coverage, every risk indicator, recent investigator answers">
          <Button variant="primary" loading={busy === "overview"} onClick={() => get("/api/report.pdf", "auditgraph-overview.pdf", "overview")}><Download className="size-4" /> Generate PDF</Button>
        </Card>
        <Card title="Investigation reports" subtitle="Scoped to the entities, questions and notes of one case">
          {invs.loading && <Loading />}
          {invs.data?.length === 0 && <Empty>Create an investigation first.</Empty>}
          <ul className="divide-y divide-line">
            {(invs.data || []).map((i) => (
              <li key={i.id} className="flex items-center gap-2 py-2">
                <FileText className="size-4 text-accent" />
                <div className="min-w-0 flex-1"><div className="truncate text-sm">{i.name}</div><div className="text-[11px] text-ink-3">{i.entities.length} entities · updated {fmtTs(i.updated_at)}</div></div>
                <Badge>{i.status.replace("_", " ")}</Badge>
                <Button size="sm" loading={busy === i.id} onClick={() => get(`/api/investigations/${i.id}/report.pdf`, `auditgraph-${i.id}.pdf`, i.id)}><Download className="size-3.5" /> PDF</Button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
