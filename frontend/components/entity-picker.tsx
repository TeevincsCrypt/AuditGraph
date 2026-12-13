"use client";
import { X } from "lucide-react";
import { useMemo, useState } from "react";
import { TypeIcon } from "@/components/entity-style";
import type { Entity } from "@/lib/api";
import { cn } from "@/lib/utils";

export function EntityPicker({ entities, value, onChange, placeholder = "Search entities…", types, className }: {
  entities: Entity[]; value: string | null; onChange: (id: string | null) => void; placeholder?: string; types?: string[]; className?: string;
}) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const sel = entities.find((e) => e.id === value);
  const matches = useMemo(() => {
    const s = q.toLowerCase();
    return entities.filter((e) => (!types || types.includes(e.type)) && (!s || e.name.toLowerCase().includes(s) || e.aliases.some((a) => a.toLowerCase().includes(s)))).slice(0, 40);
  }, [q, entities, types]);
  if (sel)
    return (
      <div className={cn("flex h-9 items-center gap-1.5 rounded-md border border-line-strong bg-panel-2 px-2.5 text-sm", className)}>
        <TypeIcon type={sel.type} /> <span className="truncate">{sel.name}</span>
        <button aria-label="Clear" onClick={() => onChange(null)} className="ml-auto text-ink-3 hover:text-ink"><X className="size-3.5" /></button>
      </div>
    );
  return (
    <div className={cn("relative", className)}>
      <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder={placeholder} className="h-9 w-full rounded-md border border-line-strong bg-panel-2 px-3 text-sm text-ink placeholder:text-ink-3 focus:border-accent focus:outline-none" />
      {open && matches.length > 0 && (
        <ul className="absolute z-30 mt-1 max-h-72 w-full overflow-auto rounded-md border border-line-strong bg-panel-2 py-1 shadow-xl">
          {matches.map((e) => (
            <li key={e.id}>
              <button onMouseDown={() => { onChange(e.id); setQ(""); setOpen(false); }} className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-sm hover:bg-line">
                <TypeIcon type={e.type} /> <span className="truncate">{e.name}</span>
                <span className="ml-auto text-[10px] text-ink-3">{e.type}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
