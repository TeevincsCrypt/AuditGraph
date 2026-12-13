"use client";
import { FileText, Quote } from "lucide-react";
import type { Evidence } from "@/lib/api";

/** Source attribution: every relation shows the source document and the exact chunk text HydraDB holds for it. */
export function EvidenceList({ items, max = 5 }: { items: Evidence[]; max?: number }) {
  if (!items.length) return <div className="text-xs text-ink-3">No evidence records attached.</div>;
  return (
    <ul className="space-y-2">
      {items.slice(0, max).map((ev, i) => (
        <li key={i} className="rounded-md border border-line bg-panel-2 p-2.5">
          <div className="flex items-center gap-1.5 text-[11px] text-ink-2">
            <FileText className="size-3 text-accent" />
            <span className="font-medium text-ink">{ev.source_id}</span>
            {ev.chunk_id && <span className="truncate font-mono text-ink-3">{ev.chunk_id.split(":").slice(-2).join(":")}</span>}
          </div>
          {ev.quote && <div className="mt-1.5 flex gap-1.5 text-xs text-ink-2"><Quote className="mt-0.5 size-3 shrink-0" /><span className="break-words">{ev.quote}</span></div>}
          {ev.passage && <Passage text={ev.passage} />}
        </li>
      ))}
    </ul>
  );
}

function Passage({ text }: { text: string }) {
  return (
    <details className="mt-1.5">
      <summary className="cursor-pointer text-[11px] text-accent">Source passage ({text.length.toLocaleString()} chars)</summary>
      <pre className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-panel-2 p-2 font-sans text-[11px] leading-relaxed text-ink-2">{text}</pre>
    </details>
  );
}
