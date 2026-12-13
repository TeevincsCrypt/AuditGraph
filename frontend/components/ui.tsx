"use client";
import { AlertOctagon, AlertTriangle, Info, Loader2 } from "lucide-react";
import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, children, title, action, subtitle }: { className?: string; children: ReactNode; title?: ReactNode; action?: ReactNode; subtitle?: ReactNode }) {
  return (
    <section className={cn("rounded-lg border border-line bg-panel", className)}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-ink">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "outline" | "danger"; size?: "sm" | "md"; loading?: boolean };
export function Button({ variant = "outline", size = "md", loading, className, children, disabled, ...rest }: BtnProps) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-7 px-2.5 text-xs" : "h-9 px-3.5 text-sm",
        variant === "primary" && "bg-accent text-[#06212a] hover:bg-[#5ee0f2]",
        variant === "outline" && "border border-line-strong bg-panel-2 text-ink hover:border-accent/60",
        variant === "ghost" && "text-ink-2 hover:bg-panel-2 hover:text-ink",
        variant === "danger" && "border border-critical/50 text-[#ff8a8a] hover:bg-critical/10",
        className,
      )}
    >
      {loading && <Loader2 className="size-3.5 animate-spin" />}
      {children}
    </button>
  );
}

export function Badge({ children, className, tone = "neutral" }: { children: ReactNode; className?: string; tone?: "neutral" | "accent" | "good" | "warn" | "bad" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium leading-none",
        tone === "neutral" && "border-line-strong bg-panel-2 text-ink-2",
        tone === "accent" && "border-accent/40 bg-accent/10 text-accent",
        tone === "good" && "border-good/40 bg-good/10 text-[#53c556]",
        tone === "warn" && "border-warning/40 bg-warning/10 text-warning",
        tone === "bad" && "border-critical/50 bg-critical/10 text-[#ff8a8a]",
        className,
      )}
    >
      {children}
    </span>
  );
}

const SEV = {
  high: { icon: AlertOctagon, label: "High", cls: "border-critical/50 bg-critical/10 text-[#ff8a8a]", dot: "bg-critical" },
  medium: { icon: AlertTriangle, label: "Medium", cls: "border-serious/50 bg-serious/10 text-serious", dot: "bg-serious" },
  low: { icon: Info, label: "Low", cls: "border-warning/40 bg-warning/10 text-warning", dot: "bg-warning" },
} as const;

/** Status color always ships with an icon + label, never color alone. */
export function Severity({ level }: { level: string }) {
  const s = SEV[level as keyof typeof SEV] ?? SEV.low;
  const Icon = s.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-semibold", s.cls)}>
      <Icon className="size-3" /> {s.label}
    </span>
  );
}
export const sevDot = (level: string) => (SEV[level as keyof typeof SEV] ?? SEV.low).dot;

export function Stat({ label, value, hint, href }: { label: string; value: ReactNode; hint?: ReactNode; href?: string }) {
  const body = (
    <div className="rounded-lg border border-line bg-panel px-4 py-3 transition-colors hover:border-line-strong">
      <div className="text-xs text-ink-2">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-ink">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-ink-3">{hint}</div>}
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-sm text-ink-2">
      <Loader2 className="size-4 animate-spin text-accent" /> {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start justify-between gap-3 rounded-md border border-critical/40 bg-critical/10 px-3 py-2 text-sm text-[#ffb3b3]">
      <span>{error}</span>
      {onRetry && <Button size="sm" variant="ghost" onClick={onRetry}>Retry</Button>}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-dashed border-line-strong px-4 py-6 text-center text-sm text-ink-2">{children}</div>;
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cn("h-9 rounded-md border border-line-strong bg-panel-2 px-3 text-sm text-ink placeholder:text-ink-3 focus:border-accent focus:outline-none", props.className)} />;
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={cn("h-9 rounded-md border border-line-strong bg-panel-2 px-2 text-sm text-ink focus:border-accent focus:outline-none", props.className)} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={cn("w-full rounded-md border border-line-strong bg-panel-2 px-3 py-2 text-sm text-ink placeholder:text-ink-3 focus:border-accent focus:outline-none", props.className)} />;
}

export function Table({ head, children, className }: { head: ReactNode[]; children: ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-x-auto", className)}>
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line text-xs text-ink-2">
            {head.map((h, i) => <th key={i} className="px-2 py-2 font-medium">{h}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}

export function SyntheticBanner() {
  return (
    <div className="mb-4 rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning">
      <AlertTriangle className="mr-1 inline size-3.5" />
      Demo workspace: every company, person, account and filing here is <b>fictional</b> (synthetic data bundled with AuditGraph). The FinanceBench benchmark uses separate, real SEC documents.
    </div>
  );
}
