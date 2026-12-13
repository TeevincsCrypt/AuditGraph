"use client";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type SimulationNodeDatum } from "d3-force";
import { memo, useMemo } from "react";
import { typeStyle } from "@/components/entity-style";
import type { Entity, Relation } from "@/lib/api";
import { relLabel } from "@/lib/utils";

type NodeData = { entity: Entity; dim: boolean; hot: boolean; selected: boolean };

const EntityNode = memo(function EntityNode({ data }: NodeProps<Node<NodeData>>) {
  const s = typeStyle(data.entity.type);
  const Icon = s.icon;
  return (
    <div
      className="flex max-w-[180px] items-center gap-1.5 rounded-md border bg-panel-2 px-2 py-1 text-[11px] shadow transition-opacity"
      style={{ borderColor: data.selected ? "#22d3ee" : data.hot ? "#22d3ee99" : s.color + "88", opacity: data.dim ? 0.25 : 1,
               boxShadow: data.selected ? "0 0 0 2px #22d3ee55" : undefined }}
      title={`${s.label}: ${data.entity.name}`}
    >
      <Handle type="target" position={Position.Top} className="!size-1 !border-0 !bg-transparent" />
      <Icon className="size-3.5 shrink-0" style={{ color: s.color }} />
      <span className="truncate text-ink">{data.entity.name}</span>
      <Handle type="source" position={Position.Bottom} className="!size-1 !border-0 !bg-transparent" />
    </div>
  );
});

const nodeTypes = { entity: EntityNode };

type SimNode = SimulationNodeDatum & { id: string };

function layout(nodes: Entity[], edges: Relation[]) {
  const sim: SimNode[] = nodes.map((n, i) => ({ id: n.id, x: Math.cos(i) * 300, y: Math.sin(i) * 300 }));
  const ids = new Set(nodes.map((n) => n.id));
  const links = edges.filter((e) => ids.has(e.from) && ids.has(e.to)).map((e) => ({ source: e.from, target: e.to }));
  const s = forceSimulation(sim)
    .force("charge", forceManyBody().strength(-520))
    .force("link", forceLink(links).id((d: any) => d.id).distance(150).strength(0.5))
    .force("collide", forceCollide(80))
    .force("center", forceCenter(0, 0))
    .stop();
  for (let i = 0; i < 350; i++) s.tick();
  return Object.fromEntries(sim.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
}

export function GraphCanvas({ nodes, edges, selectedId, highlightNodes, highlightEdges, onNode, onEdge, height = 640 }: {
  nodes: Entity[]; edges: Relation[]; selectedId?: string | null; highlightNodes?: Set<string>; highlightEdges?: Set<string>;
  onNode?: (id: string) => void; onEdge?: (id: string) => void; height?: number | string;
}) {
  const pos = useMemo(() => layout(nodes, edges), [nodes, edges]);
  const anyHot = !!(highlightNodes && highlightNodes.size);
  const rfNodes: Node<NodeData>[] = useMemo(() => nodes.map((n) => ({
    id: n.id, type: "entity", position: pos[n.id] ?? { x: 0, y: 0 },
    data: { entity: n, selected: n.id === selectedId, hot: !!highlightNodes?.has(n.id), dim: anyHot && !highlightNodes?.has(n.id) && n.id !== selectedId },
  })), [nodes, pos, selectedId, highlightNodes, anyHot]);
  const rfEdges: Edge[] = useMemo(() => edges.map((e) => {
    const hot = !!highlightEdges?.has(e.id);
    const stale = e.invalidated_at || (e.properties as any)?.status === "ended";
    return {
      id: e.id, source: e.from, target: e.to, label: hot || edges.length <= 40 ? relLabel(e.type) : undefined,
      labelStyle: { fill: hot ? "#22d3ee" : "#9aa3ad", fontSize: 9 },
      labelBgStyle: { fill: "#0f1115", fillOpacity: 0.85 },
      style: { stroke: hot ? "#22d3ee" : "#4a525e", strokeWidth: hot ? 2.5 : 1.2, opacity: anyHot && !hot ? 0.18 : 1, strokeDasharray: stale ? "4 3" : undefined },
      markerEnd: { type: MarkerType.ArrowClosed, color: hot ? "#22d3ee" : "#4a525e", width: 14, height: 14 },
    };
  }), [edges, highlightEdges, anyHot]);
  return (
    <div style={{ height }} className="rounded-lg border border-line bg-[#0c0e12]">
      <ReactFlow nodes={rfNodes} edges={rfEdges} nodeTypes={nodeTypes} fitView minZoom={0.1} maxZoom={2.5}
        onNodeClick={(_, n) => onNode?.(n.id)} onEdgeClick={(_, e) => onEdge?.(e.id)} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
        <Background color="#1d222a" gap={22} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

export function TypeLegend({ types }: { types: string[] }) {
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-ink-2">
      {types.map((t) => {
        const s = typeStyle(t);
        const I = s.icon;
        return <span key={t} className="flex items-center gap-1"><I className="size-3" style={{ color: s.color }} />{s.label}</span>;
      })}
      <span className="flex items-center gap-1"><svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" stroke="#4a525e" strokeDasharray="4 3" /></svg>ended / superseded</span>
    </div>
  );
}
