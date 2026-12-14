"use client";
// Private workspaces. The browser keeps the workspace id and its secret token in localStorage and sends them as
// X-Workspace / X-Workspace-Token. Without them the API serves the shared, read-only demo workspace.
import { useEffect, useState } from "react";

export type WsCreds = { id: string; token: string; name: string };
export type WsInfo = {
  id: string; name: string; demo: boolean; read_only: boolean;
  limits: null | { documents: { used: number; max: number }; investigations: { used: number; max: number }; max_upload_mb: number; max_extract_chars: number };
};

const CREDS = "auditgraph.workspace";
const ACTIVE = "auditgraph.active";
export const WS_EVENT = "auditgraph:workspace";

export function getCreds(): WsCreds | null {
  if (typeof window === "undefined") return null;
  try {
    const c = JSON.parse(window.localStorage.getItem(CREDS) || "null");
    return c && typeof c.id === "string" && typeof c.token === "string" ? c : null;
  } catch { return null; }
}

export function setCreds(c: WsCreds | null) {
  if (c) window.localStorage.setItem(CREDS, JSON.stringify(c)); else window.localStorage.removeItem(CREDS);
}

/** The workspace requests go to: "mine" only when this browser holds a workspace and the user chose it. */
export function activeMode(): "demo" | "mine" {
  if (typeof window === "undefined") return "demo";
  return getCreds() && window.localStorage.getItem(ACTIVE) === "mine" ? "mine" : "demo";
}

export function workspaceHeaders(): Record<string, string> {
  const c = getCreds();
  return activeMode() === "mine" && c ? { "X-Workspace": c.id, "X-Workspace-Token": c.token } : {};
}

/** Switch and reload, so every view re-reads its data from the selected workspace. */
export function switchTo(mode: "demo" | "mine") {
  window.localStorage.setItem(ACTIVE, mode);
  window.dispatchEvent(new Event(WS_EVENT));
  window.location.reload();
}

/** A portable "workspace key" to open the same workspace in another browser. Treat it like a password. */
export const exportKey = (c: WsCreds) => `${c.id}.${c.token}`;
export function parseKey(key: string): { id: string; token: string } | null {
  const m = key.trim().match(/^(ws_[0-9a-f]{16})\.([A-Za-z0-9_-]{20,})$/);
  return m ? { id: m[1], token: m[2] } : null;
}

export function useWorkspaceMode() {
  const [state, setState] = useState<{ mode: "demo" | "mine"; creds: WsCreds | null; ready: boolean }>({ mode: "demo", creds: null, ready: false });
  useEffect(() => {
    const read = () => setState({ mode: activeMode(), creds: getCreds(), ready: true });
    read();
    window.addEventListener(WS_EVENT, read);
    window.addEventListener("storage", read);
    return () => { window.removeEventListener(WS_EVENT, read); window.removeEventListener("storage", read); };
  }, []);
  return state;
}
