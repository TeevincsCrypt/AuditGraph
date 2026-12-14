"use client";
import { AlertTriangle, Lock, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui";
import { api, createWorkspace } from "@/lib/api";
import { cn } from "@/lib/utils";
import { switchTo, useWorkspaceMode, type WsInfo } from "@/lib/workspace";

/** Make a private workspace (or reopen the one this browser already holds) and switch to it. */
export function useOpenMine() {
  const { creds } = useWorkspaceMode();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function open() {
    setBusy(true); setError(null);
    try {
      if (!creds) await createWorkspace();
      switchTo("mine");
    } catch (e) { setError((e as Error).message); setBusy(false); }
  }
  return { open, busy, error, hasMine: !!creds };
}

/** Sidebar control: Demo (shared, fictional, read-only) vs the visitor's own private workspace. */
export function WorkspaceSwitcher() {
  const { mode, creds, ready } = useWorkspaceMode();
  const mine = useOpenMine();
  if (!ready) return <div className="mx-4 mb-6 h-[74px] rounded-xl bg-night-2" />;
  return (
    <div className="mx-4 mb-6 rounded-xl bg-night-2 p-1.5">
      <div className="grid grid-cols-2 gap-1" role="group" aria-label="Workspace">
        <button type="button" aria-pressed={mode === "demo"} onClick={() => mode !== "demo" && switchTo("demo")}
          className={cn("rounded-lg px-2 py-1.5 text-[12px] font-medium transition-colors", mode === "demo" ? "bg-night-3 text-white" : "text-[#a7acb3] hover:text-white")}>
          Demo
        </button>
        <button type="button" aria-pressed={mode === "mine"} disabled={mine.busy} onClick={() => mode !== "mine" && mine.open()}
          className={cn("rounded-lg px-2 py-1.5 text-[12px] font-medium transition-colors", mode === "mine" ? "bg-night-3 text-white" : "text-[#a7acb3] hover:text-white")}>
          {mine.busy ? "Creating…" : "My workspace"}
        </button>
      </div>
      <div className="flex items-center gap-1.5 px-1.5 pb-0.5 pt-2 text-[11px] text-[#8a9098]">
        {mode === "demo" ? <>Fictional data · read-only</> : <><Lock className="size-3 shrink-0" /> <span className="truncate">{creds?.name || "My workspace"} · private</span></>}
      </div>
      {mine.error && <div className="px-1.5 pb-1 text-[11px] text-[#ff8a70]">{mine.error}</div>}
    </div>
  );
}

/** Banner across app pages: what the visitor is looking at, and how to get a workspace of their own. */
export function WorkspaceBanner() {
  const { mode, ready } = useWorkspaceMode();
  const mine = useOpenMine();
  const [info, setInfo] = useState<WsInfo | null>(null);
  const [lost, setLost] = useState<string | null>(null);
  useEffect(() => {
    if (!ready || mode !== "mine") return;
    api<WsInfo>("/api/workspace").then(setInfo).catch((e) => setLost((e as Error).message));
  }, [ready, mode]);
  if (!ready) return null;
  if (mode === "demo") {
    return (
      <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-warning/50 bg-warning/15 px-4 py-2.5 text-xs text-warning-ink">
        <AlertTriangle className="size-4 shrink-0" />
        <span className="min-w-0 flex-1">
          <b>Demo workspace.</b> Every company, person, account and filing here is <b>fictional</b>, and it is read-only.
          To upload your own documents and open investigations, use a private workspace.
        </span>
        <Button size="sm" variant="primary" loading={mine.busy} onClick={mine.open}><Plus className="size-3.5" /> {mine.hasMine ? "Open my workspace" : "Create my workspace"}</Button>
        {mine.error && <span className="w-full text-critical-ink">{mine.error}</span>}
      </div>
    );
  }
  if (lost) {
    return (
      <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-critical/40 bg-critical/10 px-4 py-2.5 text-xs text-critical-ink">
        <AlertTriangle className="size-4 shrink-0" /> <span className="flex-1">{lost}</span>
        <Button size="sm" onClick={() => switchTo("demo")}>Back to the demo</Button>
      </div>
    );
  }
  return (
    <div className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line bg-panel px-4 py-2.5 text-xs text-ink-2 shadow-card">
      <Lock className="size-3.5 shrink-0 text-accent" />
      <span className="flex-1"><b className="text-ink">{info?.name || "My workspace"}</b> — private to whoever holds its key.
        Hosted beta: documents are processed by a third-party LLM (Groq), so <b className="text-ink">do not upload confidential or personal data</b>.</span>
      {info?.limits && <span className="whitespace-nowrap">{info.limits.documents.used}/{info.limits.documents.max} documents</span>}
    </div>
  );
}

/** Whether this browser may write to the active workspace (private workspace, or the demo with a maintainer key). */
export function useWorkspaceInfo() {
  const [info, setInfo] = useState<WsInfo | null>(null);
  const [hasAdminKey, setHasAdminKey] = useState(false);
  useEffect(() => {
    setHasAdminKey(!!window.localStorage.getItem("auditgraph.apiKey"));
    api<WsInfo>("/api/workspace").then(setInfo).catch(() => {});
  }, []);
  return { info, canWrite: !!info && (!info.read_only || hasAdminKey), hasAdminKey };
}

/** Shown in place of a write form in the read-only demo. */
export function ReadOnlyNotice({ what }: { what: string }) {
  const mine = useOpenMine();
  return (
    <div className="space-y-3 text-sm text-ink-2">
      <p>The demo workspace is shared and read-only. {what} in a private workspace of your own: it starts empty, and only this browser holds its key.</p>
      <Button variant="primary" className="w-full" loading={mine.busy} onClick={mine.open}><Plus className="size-4" /> {mine.hasMine ? "Open my workspace" : "Create my workspace"}</Button>
      {mine.error && <p className="text-xs text-critical-ink">{mine.error}</p>}
    </div>
  );
}
