"use client";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, Input, Loading, PageHeader } from "@/components/ui";
import { useOpenMine } from "@/components/workspace";
import { api, API_URL, openWorkspace } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { exportKey, parseKey, setCreds, switchTo, useWorkspaceMode, type WsInfo } from "@/lib/workspace";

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
        <WorkspaceCard />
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
        <Card title="Maintainer key" subtitle="Only for the people who run this server: it unlocks writes to the shared demo workspace (AUDITGRAPH_API_KEY). Visitors do not need it; use a private workspace instead.">
          <div className="flex gap-2"><Input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="API key" className="flex-1" /><Button onClick={save}>{saved ? "Saved" : "Save"}</Button></div>
        </Card>
      </div>
    </div>
  );
}

function Kv({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex items-center justify-between gap-3 border-b border-line pb-1.5"><span className="text-ink-2">{k}</span><span className="text-right">{v}</span></div>;
}

function WorkspaceCard() {
  const { mode, creds, ready } = useWorkspaceMode();
  const info = useApi<WsInfo>(ready ? "/api/workspace" : null, [mode]);
  const mine = useOpenMine();
  const [name, setName] = useState("");
  const [keyIn, setKeyIn] = useState("");
  const [shown, setShown] = useState(false);
  const [copied, setCopied] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => { if (info.data && !info.data.demo) setName(info.data.name); }, [info.data]);

  async function rename() {
    setBusy("rename"); setMsg(null);
    try {
      const r = await api<WsInfo>("/api/workspace", { method: "PATCH", body: JSON.stringify({ name }) });
      if (creds) setCreds({ ...creds, name: r.name });
      info.reload(); setMsg("Renamed.");
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(null); }
  }
  async function remove() {
    if (!confirm("Permanently delete this workspace? Its graph in HydraDB (entities, facts, source passages), investigations, notes and question history are erased. This cannot be undone.")) return;
    setBusy("delete"); setMsg(null);
    try { await api("/api/workspace", { method: "DELETE" }); setCreds(null); switchTo("demo"); }
    catch (e) { setMsg((e as Error).message); setBusy(null); }
  }
  async function useKey() {
    const k = parseKey(keyIn);
    if (!k) { setMsg("That does not look like a workspace key (ws_… followed by a dot and the secret)."); return; }
    if (creds && creds.id !== k.id && !confirm("This browser already holds a workspace. Replace it with the one for this key? Keep a copy of the current key first if you still need it.")) return;
    setBusy("open"); setMsg(null);
    try { await openWorkspace(k.id, k.token); switchTo("mine"); } catch (e) { setMsg((e as Error).message); setBusy(null); }
  }
  async function copy() {
    if (!creds) return;
    await navigator.clipboard.writeText(exportKey(creds)).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }, () => setShown(true));
  }

  return (
    <Card title="Workspace" subtitle="Your data lives in a private workspace: its own HydraDB namespace and its own case records. The demo is shared and read-only.">
      <div className="space-y-3 text-sm">
        <Kv k="Active" v={info.data ? (info.data.demo ? <Badge tone="warn">Demo · fictional</Badge> : <Badge tone="good">{info.data.name} · private</Badge>) : "…"} />
        {info.error && <ErrorBox error={info.error} />}
        {info.data?.limits && <>
          <Kv k="Documents" v={`${info.data.limits.documents.used} of ${info.data.limits.documents.max}`} />
          <Kv k="Investigations" v={`${info.data.limits.investigations.used} of ${info.data.limits.investigations.max}`} />
        </>}
        {mode === "mine" && creds && !info.error && <>
          <div className="flex gap-2"><Input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} className="flex-1" aria-label="Workspace name" />
            <Button onClick={rename} loading={busy === "rename"} disabled={!name.trim() || name === info.data?.name}>Rename</Button></div>
          <div>
            <div className="mb-1 text-xs text-ink-2">Workspace key — anyone with it can open this workspace. Use it to continue in another browser; keep it like a password.</div>
            <div className="flex gap-2">
              <Input readOnly value={shown ? exportKey(creds) : "•".repeat(32)} className="flex-1 font-mono text-xs" aria-label="Workspace key" />
              <Button onClick={() => setShown((v) => !v)}>{shown ? "Hide" : "Show"}</Button>
              <Button onClick={copy}>{copied ? "Copied" : "Copy"}</Button>
            </div>
          </div>
          <Button variant="danger" loading={busy === "delete"} onClick={remove}>Delete this workspace and all its data</Button>
        </>}
        {mode === "demo" && <Button variant="primary" loading={mine.busy} onClick={mine.open}>{mine.hasMine ? "Switch to my workspace" : "Create my private workspace"}</Button>}
        <div className="border-t border-line pt-3">
          <div className="mb-1 text-xs text-ink-2">Open a workspace with its key</div>
          <div className="flex gap-2"><Input type="password" value={keyIn} onChange={(e) => setKeyIn(e.target.value)} placeholder="ws_…" className="flex-1" aria-label="Workspace key to open" />
            <Button onClick={useKey} loading={busy === "open"} disabled={!keyIn.trim()}>Open</Button></div>
        </div>
        {(msg || mine.error) && <p className="text-xs text-ink-2">{msg || mine.error}</p>}
      </div>
    </Card>
  );
}
