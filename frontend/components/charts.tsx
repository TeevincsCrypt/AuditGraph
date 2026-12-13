"use client";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const AXIS = { stroke: "#d3d7de", tick: { fill: "#4f5661", fontSize: 11 } };

function Tip({ active, payload, label, unit }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-panel px-2.5 py-1.5 text-xs shadow-card">
      <div className="mb-0.5 text-ink-2">{payload[0].payload.full ?? label ?? payload[0].payload.label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-1.5 text-ink">
          <span className="size-2 rounded-sm" style={{ background: p.color || p.payload.color }} />
          {p.name}: <b className="tabular">{typeof p.value === "number" ? p.value.toLocaleString(undefined, { maximumFractionDigits: 4 }) : p.value}{unit}</b>
        </div>
      ))}
    </div>
  );
}

/** Single-series horizontal bars (magnitude): one hue, no legend, value labelled at the bar end. */
export function HBar({ data, color = "#4a7fb5", unit = "", height }: { data: { label: string; value: number }[]; color?: string; unit?: string; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(120, data.length * 30 + 20)}>
      <BarChart data={data} layout="vertical" margin={{ left: 4, right: 36, top: 4, bottom: 4 }} barCategoryGap={6}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey="label" width={170} {...AXIS} axisLine={false} tickLine={false} />
        <Tooltip content={<Tip unit={unit} />} cursor={{ fill: "rgba(18,20,23,0.04)" }} />
        <Bar dataKey="value" name="Count" fill={color} radius={[0, 4, 4, 0]} maxBarSize={16} isAnimationActive={false}>
          <LabelList dataKey="value" position="right" fill="#121417" fontSize={11} formatter={(v: any) => `${v}${unit}`} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Two systems compared on one measure: one axis, fixed categorical order (Vector RAG = slot 1, Graph RAG = slot 2), direct labels. */
export function CompareBars({ data, unit = "", height = 220, format }: { data: { label: string; vector: number; graph: number }[]; unit?: string; height?: number; format?: (v: number) => string }) {
  const f = format ?? ((v: number) => `${v}${unit}`);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: 0, right: 8, top: 18, bottom: 0 }} barGap={2} barCategoryGap="28%">
        <CartesianGrid vertical={false} stroke="#e6e8ec" />
        <XAxis dataKey="label" {...AXIS} tickLine={false} />
        <YAxis {...AXIS} tickLine={false} axisLine={false} width={56} tickFormatter={(v) => f(v)} />
        <Tooltip content={<Tip unit={unit} />} cursor={{ fill: "rgba(18,20,23,0.04)" }} />
        <Bar dataKey="vector" name="Vector RAG" fill="#4a7fb5" radius={[4, 4, 0, 0]} maxBarSize={34} isAnimationActive={false}>
          <LabelList dataKey="vector" position="top" fill="#121417" fontSize={11} formatter={(v: any) => f(v)} />
        </Bar>
        <Bar dataKey="graph" name="Graph RAG (AuditGraph)" fill="#e0a800" radius={[4, 4, 0, 0]} maxBarSize={34} isAnimationActive={false}>
          <LabelList dataKey="graph" position="top" fill="#121417" fontSize={11} formatter={(v: any) => f(v)} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Thin paired vertical bars (reference-design style): one shared axis, legend dots below, tooltip per bar.
 *  The gold series is below 3:1 contrast on white, so the caller must also offer a table view of the same numbers. */
export function PairBars({ data, height = 230 }: { data: { label: string; full: string; vector: number; graph: number }[]; height?: number }) {
  return (
    <div>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} margin={{ left: 0, right: 0, top: 8, bottom: 0 }} barGap={4} barCategoryGap="30%">
          <XAxis dataKey="label" tick={{ fill: "#4f5661", fontSize: 12 }} axisLine={false} tickLine={false} />
          <YAxis hide domain={[0, 100]} />
          <Tooltip content={<Tip unit="%" />} cursor={{ fill: "rgba(18,20,23,0.04)" }} />
          <Bar dataKey="graph" name="Graph RAG" fill="#e0a800" radius={[6, 6, 6, 6]} barSize={12} isAnimationActive={false} />
          <Bar dataKey="vector" name="Vector RAG" fill="#4a7fb5" radius={[6, 6, 6, 6]} barSize={12} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
      <div className="mt-1 flex justify-center gap-6 text-[13px] text-ink-2">
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-series-2" /> Graph RAG</span>
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-full bg-series-1" /> Vector RAG</span>
      </div>
    </div>
  );
}

export function Legend2() {
  return (
    <div className="flex flex-wrap gap-4 text-xs text-ink-2">
      <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-series-1" /> Vector RAG (baseline)</span>
      <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-series-2" /> Graph RAG (AuditGraph: SelfGraph + HydraDB)</span>
    </div>
  );
}

export function SeverityBar({ by }: { by: Record<string, number> }) {
  const rows = [
    { k: "high", label: "High", color: "#dc3c3d" },
    { k: "medium", label: "Medium", color: "#f18a59" },
    { k: "low", label: "Low", color: "#fbb315" },
  ];
  const total = rows.reduce((s, r) => s + (by[r.k] || 0), 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 w-full gap-[2px] overflow-hidden rounded">
        {rows.map((r) => (by[r.k] ? <div key={r.k} title={`${r.label}: ${by[r.k]}`} style={{ width: `${(by[r.k] / total) * 100}%`, background: r.color }} /> : null))}
      </div>
    </div>
  );
}

export { Cell };
