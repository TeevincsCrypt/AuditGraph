import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

export const fmtDate = (s?: string | null) => (s ? s.slice(0, 10) : "—");
export const fmtTs = (t?: number) => (t ? new Date(t * 1000).toLocaleString() : "—");
export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
export const relLabel = (t: string) => t.replace(/_/g, " ").toLowerCase();

export function propsText(p?: Record<string, unknown>) {
  if (!p) return "";
  return Object.entries(p)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "number" && k.includes("percent") ? v + "%" : String(v)}`)
    .join(" · ");
}
