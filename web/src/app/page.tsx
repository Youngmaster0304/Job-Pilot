import Link from "next/link";
import {
  Radar,
  FileCheck2,
  BellRing,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";
import { Logo } from "@/components/ui";
import { SearchDemo } from "@/components/search-demo";
import { StatsStrip } from "@/components/stats-strip";

const STEPS = [
  {
    n: "01",
    icon: ShieldCheck,
    title: "Tell us about you",
    body: "Add your resume once. JobPilot builds your experience bank — real bullets, stable ids, nothing invented.",
  },
  {
    n: "02",
    icon: Radar,
    title: "The agent searches",
    body: "Hybrid retrieval across 12 boards and 14,000+ roles, ranked against your profile — not a generic keyword match.",
  },
  {
    n: "03",
    icon: FileCheck2,
    title: "Tailored resume + ATS score",
    body: "For each JD: a grounded rewrite with per-bullet accept/reject, a gap report, and an ATS-safe export.",
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-line bg-card/90 backdrop-blur sticky top-0 z-10">
        <div className="mx-auto max-w-6xl px-4 h-16 flex items-center justify-between">
          <Logo />
          <nav aria-label="Primary" className="flex items-center gap-2 sm:gap-4">
            <a
              href="#how"
              className="hidden sm:inline text-sm text-muted-ink hover:text-primary transition-colors duration-150"
            >
              How it works
            </a>
            <a
              href="#search"
              className="hidden sm:inline text-sm text-muted-ink hover:text-primary transition-colors duration-150"
            >
              Search
            </a>
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 rounded-md bg-primary text-white border border-primary px-4 py-2 text-sm font-medium hover:bg-primary-deep transition-colors duration-150"
            >
              Sign in
              <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero — funnel step 0, staggered reveal */}
        <section className="mx-auto max-w-6xl px-4 pt-16 pb-12 sm:pt-24">
          <div className="max-w-3xl space-y-6">
            <p className="reveal reveal-1 font-mono text-xs sm:text-sm text-primary uppercase tracking-widest border border-line rounded px-2.5 py-1 inline-block bg-card">
              ai job search agent · free tiers only
            </p>
            <h1 className="reveal reveal-2 text-4xl sm:text-6xl font-semibold leading-[1.05] tracking-tight text-ink">
              Job hunting, run by
              <br />
              an agent that knows
              <br />
              <span className="text-primary">your real experience</span>
              <span className="text-accent font-mono">_</span>
            </h1>
            <p className="reveal reveal-3 text-lg text-muted-ink leading-relaxed max-w-2xl">
              JobPilot asks about you and your resume, searches every board you
              care about, and builds a tailored resume for each job description
              — with an ATS score and zero invented claims. You approve every
              line.
            </p>
            <div className="reveal reveal-4 flex flex-wrap gap-3">
              <Link
                href="/login"
                className="inline-flex items-center gap-2 rounded-md bg-accent text-black border border-accent px-6 py-3 text-sm font-semibold hover:brightness-95 transition-all duration-150"
              >
                Start free — no card
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <a
                href="#search"
                className="inline-flex items-center gap-2 rounded-md bg-card text-ink border border-line px-6 py-3 text-sm font-medium hover:border-primary hover:text-primary transition-colors duration-150"
              >
                Try live search
              </a>
            </div>
          </div>
        </section>

        {/* Stats */}
        <section className="mx-auto max-w-6xl px-4 pb-14">
          <StatsStrip />
        </section>

        {/* How it works — the3-step funnel */}
        <section id="how" className="border-y border-line bg-card">
          <div className="mx-auto max-w-6xl px-4 py-14">
            <h2 className="font-mono text-xs text-primary uppercase tracking-widest mb-8">
              how it works
            </h2>
            <ol className="grid gap-8 md:grid-cols-3">
              {STEPS.map((step) => (
                <li key={step.n} className="space-y-3">
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-2xl font-semibold text-accent">
                      {step.n}
                    </span>
                    <step.icon className="h-5 w-5 text-primary" aria-hidden />
                  </div>
                  <h3 className="font-semibold text-ink">{step.title}</h3>
                  <p className="text-sm text-muted-ink leading-relaxed">
                    {step.body}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Live search */}
        <section id="search" className="mx-auto max-w-6xl px-4 py-14">
          <div className="grid gap-10 lg:grid-cols-12">
            <div className="lg:col-span-4 space-y-3">
              <h2 className="font-mono text-xs text-primary uppercase tracking-widest">
                live search
              </h2>
              <p className="text-2xl font-semibold text-ink leading-snug">
                Search the corpus right now — no account needed.
              </p>
              <p className="text-sm text-muted-ink leading-relaxed">
                Hybrid retrieval: Postgres FTS + local embeddings fused with
                weighted RRF. Same engine the agent runs on.
              </p>
            </div>
            <div className="lg:col-span-8">
              <SearchDemo initialQuery="ml intern india" />
            </div>
          </div>
        </section>

        {/* Privacy strip */}
        <section className="border-t border-line bg-primary text-white">
          <div className="mx-auto max-w-6xl px-4 py-12 grid gap-6 sm:grid-cols-3">
            <div className="space-y-2">
              <ShieldCheck className="h-5 w-5 text-accent" aria-hidden />
              <h3 className="font-semibold">Your data, deletable</h3>
              <p className="text-sm text-sky-100 leading-relaxed">
                One click removes your profile, resumes, feedback and alerts.
                Resume text never reaches logs.
              </p>
            </div>
            <div className="space-y-2">
              <BellRing className="h-5 w-5 text-accent" aria-hidden />
              <h3 className="font-semibold">Alerts you control</h3>
              <p className="text-sm text-sky-100 leading-relaxed">
                Opt-in only, weekly default, sends only above your threshold,
                one-click unsubscribe on every digest.
              </p>
            </div>
            <div className="space-y-2">
              <FileCheck2 className="h-5 w-5 text-accent" aria-hidden />
              <h3 className="font-semibold">No fabricated claims</h3>
              <p className="text-sm text-sky-100 leading-relaxed">
                Every tailored line traces to a source bullet. Validation runs
                in pure code — no LLM self-approval.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line py-6">
        <div className="mx-auto max-w-6xl px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <Logo />
          <p className="font-mono text-xs text-muted-ink">
            built on free tiers · no credit card · Phase A
          </p>
        </div>
      </footer>
    </div>
  );
}
