import { ArrowRight, Bot, CheckCircle2, FileSearch, GitBranch, Network, Quote, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { LandingProof, LandingStatus } from "@/components/landing-live";
import { Logo } from "@/components/shell";

// Marketing page. Every benchmark figure on it is fetched from the API at view time (components/landing-live.tsx);
// nothing here is a hardcoded result. Prices are the *proposed* tiers from docs/GO_TO_MARKET.md.

const STEPS = [
  { icon: FileSearch, title: "Ingest filings", body: "Upload annual reports, registry extracts, bank-transfer CSVs and news. Files are validated, size-limited and parsed server-side." },
  { icon: GitBranch, title: "SelfGraph extracts the graph", body: "Text becomes typed entities and relationships (ownership, directorships, payments, filings), each one tied to the sentence it came from." },
  { icon: Network, title: "HydraDB stores and traverses it", body: "Multi-hop questions become graph walks: who owns whom, which accounts move money between related parties, what changed and when." },
  { icon: Bot, title: "Answers show their path", body: "The AI investigator answers only from retrieved evidence, shows the graph path it used and links every claim to a source." },
];

const PRICING = [
  { name: "Starter", price: "$49", unit: "/ user / month", for: "Individual analysts, journalists, small firms", items: ["1 workspace", "Up to 500 documents / month", "AI investigator and PDF reports", "Community support"] },
  { name: "Professional", price: "$199", unit: "/ user / month, min. 3 seats", for: "Compliance and audit teams", items: ["Unlimited investigations", "5,000 documents / month", "Shared cases, notes and API access", "Data-source connectors, priority support"], featured: true },
  { name: "Enterprise", price: "Custom", unit: "annual", for: "Banks and large audit networks", items: ["Private deployment with customer-hosted HydraDB", "SSO/SAML and audit logs", "Custom ontologies and risk rules", "SLAs and on-prem model choice"] },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-bg">
      <header className="sticky top-0 z-20 border-b border-line/70 bg-bg/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-5">
          <Link href="/" className="flex items-center gap-2 text-base font-extrabold tracking-tight"><Logo size={30} /> AUDIT<span className="-ml-2 text-accent">GRAPH</span></Link>
          <nav className="hidden gap-5 text-sm font-medium text-ink-2 md:flex">
            <a href="#how" className="hover:text-ink">How it works</a>
            <a href="#proof" className="hover:text-ink">Benchmark</a>
            <a href="#pricing" className="hover:text-ink">Pricing</a>
            <a href="https://github.com/TeevincsCrypt/AuditGraph" className="hover:text-ink">GitHub</a>
          </nav>
          <Link href="/overview" className="ml-auto inline-flex h-10 items-center gap-1.5 rounded-xl bg-night px-4 text-xs font-bold uppercase tracking-wider text-white transition-colors hover:bg-night-3">
            Open the app <ArrowRight className="size-4" />
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5">
        <section className="grid items-center gap-10 py-14 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-line-strong bg-panel px-3 py-1 text-xs font-semibold text-ink-2">
              <span className="size-1.5 rounded-full bg-brand" /> Corporate intelligence &amp; financial risk investigation
            </span>
            <h1 className="mt-5 text-4xl font-extrabold leading-[1.05] tracking-tight text-ink sm:text-6xl">
              Connect the facts.<br /><span className="relative inline-block">Uncover the risks.<span className="absolute inset-x-0 bottom-1 -z-10 h-3 bg-brand sm:h-4" /></span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-ink-2">
              AuditGraph turns filings, registries and transaction records into a knowledge graph, then answers investigation
              questions with the ownership chain, money flow and source documents behind every claim.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/overview" className="inline-flex h-12 items-center gap-2 rounded-xl bg-brand px-6 text-sm font-bold uppercase tracking-wider text-ink transition-colors hover:bg-brand-strong">
                Explore the live demo <ArrowRight className="size-4" />
              </Link>
              <a href="#proof" className="inline-flex h-12 items-center rounded-xl border border-ink/15 bg-panel px-6 text-sm font-bold uppercase tracking-wider text-ink transition-colors hover:border-ink/40">
                See the benchmark
              </a>
            </div>
            <LandingStatus />
          </div>
          <HeroPreview />
        </section>

        <section id="how" className="scroll-mt-20 py-12">
          <SectionTitle kicker="How it works" title="From documents to a traceable answer" />
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(({ icon: Icon, title, body }, i) => (
              <div key={title} className="rounded-2xl border border-line/70 bg-panel p-5 shadow-card">
                <div className="flex items-center justify-between">
                  <span className="grid size-10 place-items-center rounded-xl bg-night text-brand"><Icon className="size-5" /></span>
                  <span className="text-xs font-bold text-ink-3">0{i + 1}</span>
                </div>
                <h3 className="mt-4 text-base font-bold text-ink">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-2">{body}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="proof" className="scroll-mt-20 py-12">
          <SectionTitle kicker="Proof" title="Graph RAG vs vector RAG on FinanceBench"
            body="150 questions over 84 real SEC filings. Both systems get the same documents, the same chunks, the same embedding model and the same top-k. These numbers are loaded from the latest committed results, and `make eval` reruns all of them." />
          <LandingProof />
        </section>

        <section id="pricing" className="scroll-mt-20 py-12">
          <SectionTitle kicker="Pricing" title="Proposed plans" body="Proposed prices for discussion with design partners. They are not validated and there are no paying customers yet." />
          <div className="mt-8 grid gap-4 lg:grid-cols-3">
            {PRICING.map((p) => (
              <div key={p.name} className={p.featured ? "rounded-2xl bg-night p-6 text-white shadow-card" : "rounded-2xl border border-line/70 bg-panel p-6 shadow-card"}>
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold uppercase tracking-wider">{p.name}</h3>
                  {p.featured && <span className="rounded-full bg-brand px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-ink">For teams</span>}
                </div>
                <div className="mt-4 flex items-baseline gap-1.5"><span className="text-4xl font-extrabold tracking-tight">{p.price}</span><span className={p.featured ? "text-xs text-[#b4b9c0]" : "text-xs text-ink-3"}>{p.unit}</span></div>
                <p className={p.featured ? "mt-1 text-sm text-[#b4b9c0]" : "mt-1 text-sm text-ink-2"}>{p.for}</p>
                <ul className="mt-5 space-y-2 text-sm">
                  {p.items.map((it) => <li key={it} className="flex gap-2"><CheckCircle2 className={p.featured ? "mt-0.5 size-4 shrink-0 text-brand" : "mt-0.5 size-4 shrink-0 text-accent"} />{it}</li>)}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <section className="py-12">
          <div className="flex flex-col items-start justify-between gap-6 rounded-3xl bg-brand p-8 sm:flex-row sm:items-center sm:p-10">
            <div>
              <h2 className="text-3xl font-extrabold tracking-tight text-ink">Open a case in the demo workspace</h2>
              <p className="mt-2 max-w-xl text-ink/80">The demo uses a fictional company network, so you can test ownership chains, circular payments and director overlaps without real personal data.</p>
            </div>
            <Link href="/overview" className="inline-flex h-12 shrink-0 items-center gap-2 rounded-xl bg-night px-6 text-sm font-bold uppercase tracking-wider text-white transition-colors hover:bg-night-3">
              Open the app <ArrowRight className="size-4" />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-line/70 py-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 text-xs text-ink-3">
          <span>AuditGraph: built on HydraDB (graph database) and SelfGraph (text-to-graph). Risk indicators are leads for review, not findings of wrongdoing.</span>
          <span className="flex gap-4"><Link href="/benchmarks" className="hover:text-ink">Benchmark details</Link><a href="https://github.com/TeevincsCrypt/AuditGraph" className="hover:text-ink">Source code</a></span>
        </div>
      </footer>
    </div>
  );
}

function SectionTitle({ kicker, title, body }: { kicker: string; title: string; body?: string }) {
  return (
    <div className="max-w-2xl">
      <div className="text-xs font-bold uppercase tracking-[0.16em] text-accent">{kicker}</div>
      <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">{title}</h2>
      {body && <p className="mt-3 leading-relaxed text-ink-2">{body}</p>}
    </div>
  );
}

/** Static preview of an investigator answer, built from the fictional demo dataset and labelled as such. */
function HeroPreview() {
  // Taken from the fictional demo dataset (datasets/demo/transactions.csv, TX-1001..TX-1004).
  const path = [
    { name: "Meridian Treasury Services Ltd", rel: "paid £2.50m (loan drawdown) to", cite: "TX-1001" },
    { name: "Ostrava Trading FZE", rel: "paid £2.38m (facility repayment) to", cite: "TX-1002" },
    { name: "Halcyon Trade Finance Ltd", rel: "paid £2.31m (advisory fee) to", cite: "TX-1003" },
    { name: "Greyline Nominees Ltd", rel: "paid £2.25m (share subscription) back to", cite: "TX-1004" },
    { name: "Meridian Treasury Services Ltd", rel: "", cite: "" },
  ];
  return (
    <div className="relative">
      <div className="rounded-3xl bg-night p-5 text-white shadow-card">
        <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.14em] text-[#9aa0a8]">
          <span>AI investigator</span><span className="rounded-full bg-night-3 px-2 py-0.5 normal-case tracking-normal">fictional demo data</span>
        </div>
        <div className="mt-3 flex gap-2 rounded-2xl bg-night-2 p-3 text-sm">
          <Quote className="size-4 shrink-0 text-brand" />
          Does money that leaves Meridian Treasury come back to it?
        </div>
        <div className="mt-4 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#9aa0a8]">Graph path</div>
        <ol className="mt-2 space-y-1.5">
          {path.map((p, i) => (
            <li key={i}>
              <div className="flex items-center gap-2 rounded-xl bg-night-2 px-3 py-2 text-sm font-semibold">
                <span className={i === 0 || i === path.length - 1 ? "size-2 rounded-full bg-brand" : "size-2 rounded-full bg-[#7aa7d6]"} />{p.name}
                {p.cite && <span className="ml-auto text-[10px] font-medium text-[#9aa0a8]">{p.cite}</span>}
              </div>
              {p.rel && <div className="py-0.5 pl-6 text-[11px] text-[#9aa0a8]">↓ {p.rel}</div>}
            </li>
          ))}
        </ol>
      </div>
      <div className="relative z-10 -mt-4 ml-auto mr-6 w-72 rounded-2xl border border-line/70 bg-panel p-4 shadow-card">
        <div className="flex items-center gap-1.5 text-xs font-bold text-critical-ink"><ShieldAlert className="size-4" /> Circular fund flow</div>
        <p className="mt-1 text-xs leading-relaxed text-ink-2">Lead for review: 90% of the money returns to its source within 40 days, through three counterparties.</p>
      </div>
    </div>
  );
}
