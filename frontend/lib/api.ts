// Thin client for the AuditGraph FastAPI backend. Every number the UI shows comes from these calls.
import { getCreds, setCreds, workspaceHeaders, type WsCreds } from "./workspace";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export function apiKey(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("auditgraph.apiKey");
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const key = apiKey();
  if (key) headers.set("X-API-Key", key);
  for (const [k, v] of Object.entries(workspaceHeaders())) headers.set(k, v);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiError(0, `Cannot reach the AuditGraph API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      msg = body.detail ? (typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail)) : body.error || msg;
    } catch {}
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : res.blob()) as Promise<T>;
}

export const post = <T,>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined });

/** Create a private workspace, remember it in this browser, and make it the active one. */
export async function createWorkspace(name = "My workspace"): Promise<WsCreds> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/workspaces`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }), cache: "no-store" });
  } catch {
    throw new ApiError(0, `Cannot reach the AuditGraph API at ${API_URL}.`);
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, body.detail || `${res.status} ${res.statusText}`);
  const creds = { id: body.id, token: body.token, name: body.name };
  setCreds(creds);
  return creds;
}

/** Check a workspace key (id + token) against the API before storing it. */
export async function openWorkspace(id: string, token: string): Promise<WsCreds> {
  const res = await fetch(`${API_URL}/api/workspace`, { headers: { "X-Workspace": id, "X-Workspace-Token": token }, cache: "no-store" }).catch(() => null);
  if (!res) throw new ApiError(0, `Cannot reach the AuditGraph API at ${API_URL}.`);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, body.detail || "That workspace key was not accepted.");
  const creds = { id, token, name: body.name };
  setCreds(creds);
  return creds;
}

export const hasWorkspace = () => !!getCreds();

export async function download(path: string, filename: string) {
  const blob = await api<Blob>(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

// ---- Types mirroring backend responses ----
export type Entity = {
  id: string; type: string; name: string; aliases: string[]; properties: Record<string, unknown>;
  source_count: number; placeholder?: boolean;
};
export type Evidence = { source_id: string; source_version?: string; chunk_id: string | null; quote: string | null; passage?: string | null; confidence?: number | null };
export type Relation = {
  id: string; type: string; from: string; to: string; properties: Record<string, unknown>;
  event_time: string | null; created_at?: string; invalidated_at?: string | null; revision?: number;
  is_current?: boolean; source_count?: number; evidence?: Evidence[]; fid?: string;
};
export type Graph = { nodes: Entity[]; edges: Relation[] };
export type Indicator = {
  id: string; category: string; severity: "high" | "medium" | "low"; title: string; rule: string;
  entities: string[]; entity_names?: string[]; relations: string[]; detail: Record<string, unknown>;
};
export type RiskReport = { disclaimer: string; indicators: Indicator[]; counts: Record<string, number>; by_severity: Record<string, number> };
export type Job = {
  id: string; filename: string; kind: string; size: number; status: string; error: string | null;
  stage_log: { stage: string; at: number; detail?: string }[]; result: Record<string, any>; created_at: number; updated_at: number;
  investigation_id: string | null;
};
export type PathStep = { relation_id: string; type: string; from: string; to: string; direction: string; entity: string };
export type GraphPath = { id: string; from: string; to: string; steps: PathStep[]; names: string[] };
export type Answer = {
  id?: string; question: string; as_of: string | null; interpretation: Record<string, any>; direct_answer: string;
  key_findings: { finding: string; citations: string[] }[]; historical_context: string; confidence: string;
  confidence_reason: string; limitations: string[]; follow_up_questions: string[]; invalid_citations_removed: string[];
  entities: (Entity & { matched?: string; how?: string })[]; paths: GraphPath[]; facts: Relation[];
  sources: { sid: string; source_id: string; chunk_id: string | null; text: string; score?: number; routed?: boolean }[];
  subgraph: Graph; insufficient_evidence: boolean; timings: Record<string, number>; usage: Record<string, any>; model: string;
  retrieval?: { tiers?: unknown; reason?: unknown; filing_routes?: FilingRoute[] } | null;
};
export type FilingRoute = { company: string; company_name?: string; years: number[]; filings_available: string[]; filings_selected: string[]; sources: string[]; passages: string[] };
export type Investigation = {
  id: string; name: string; description: string; status: string; entities: string[]; findings: Record<string, unknown>[];
  created_at: number; updated_at: number;
};
