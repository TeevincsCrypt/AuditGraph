"use client";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, Input, Loading, PageHeader } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { useApi } from "@/lib/hooks";

type Health = { store: string; namespace: string; llm_provider: string; llm_model: string; extraction_model: string; selfgraph_version: string;
  groq_configured: boolean; demo_data: boolean; hydradb: { connected: boolean; uri_scheme?: string; entities_in_namespace?: number; error?: string } };

export default function Settings() {
  const h = useApi<Health>("/api/health");
  const [key, setKey] = useState("");
  const [saved, setSaved] = useState(false);
  useEffect(() => { setKey(localStorage.getItem("auditgraph.apiKey") || ""); }, []);
  function save() {
    if (key) localStorage.setItem("auditgraph.apiKey", key); else localStorage.removeItem("auditgraph.apiKey");
    setSaved(true); setTimeout(() => setSaved(false), 1500);
  }
  return (
    <div>
      <PageHeader title="Settings" description="Connection status and configuration. Secrets (Groq key, HydraDB token) live only on the server and are never sent to the browser." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Backend connection">
          <div className="space-y-2 text-sm">
            <Kv k="API URL" v={<code className="text-accent">{API_URL}</code>} />
            {h.loading && <Loading />}
            {h.error && <ErrorBox error={h.error} onRetry={h.reload} />}
            {h.data && <>
              <Kv k="Graph database" v={<>{h.data.store === "hydradb" ? "HydraDB" : h.data.store} {h.data.hydradb.connected ? <Badge tone="good">connected</Badge> : <Badge tone="bad">disconnected</Badge>}</>} />
              <Kv k="Protocol" v={h.data.hydradb.uri_scheme || "—"} />
              <Kv k="Namespace" v={<>{h.data.namespace} {h.data.demo_data && <Badge tone="warn">fictional demo data</Badge>}</>} />
              <Kv k="Entities in namespace" v={h.data.hydradb.entities_in_namespace ?? "—"} />
              <Kv k="Text-to-graph" v={`SelfGraph ${h.data.selfgraph_version}`} />
              <Kv k="LLM provider" v={<>{h.data.llm_provider} {h.data.groq_configured ? <Badge tone="good">key configured</Badge> : <Badge tone="bad">no key</Badge>}</>} />
              <Kv k="Investigator model" v={h.data.llm_model} />
              <Kv k="Extraction model" v={h.data.extraction_model} />
            </>}
          </div>
        </Card>
        <Card title="Write access key" subtitle="Required only if the server sets AUDITGRAPH_API_KEY. Stored in this browser's localStorage and sent as X-API-Key on uploads and edits.">
          <div className="flex gap-2"><Input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="API key" className="flex-1" /><Button onClick={save}>{saved ? "Saved" : "Save"}</Button></div>
        </Card>
      </div>
    </div>
  );
}

function Kv({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex items-center justify-between gap-3 border-b border-line pb-1.5"><span className="text-ink-2">{k}</span><span className="text-right">{v}</span></div>;
}
