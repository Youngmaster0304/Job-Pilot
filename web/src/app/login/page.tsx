import { Suspense } from "react";
import { Logo } from "@/components/ui";
import { LoginForm } from "@/components/login-form";

export default function LoginPage() {
  return (
    <main className="min-h-screen grid lg:grid-cols-2">
      {/* Left: brand panel (flat, funnel-style) */}
      <section className="hidden lg:flex flex-col justify-between p-10 bg-primary text-white">
        <Logo href="/" />
        <div className="space-y-5 max-w-md">
          <h1 className="font-mono text-3xl font-semibold leading-tight">
            Your AI job
            <br />
            search agent<span className="text-accent">_</span>
          </h1>
          <p className="text-sky-100 leading-relaxed">
            Tell JobPilot about you and your resume. It searches 12 job boards,
            ranks matches against your profile, and builds a tailored resume
            with an ATS score — every claim traceable to your real experience.
          </p>
          <ul className="space-y-2 text-sm text-sky-100">
            <li className="flex gap-2">
              <span className="text-accent" aria-hidden>01</span> Answer a few
              questions, add your resume
            </li>
            <li className="flex gap-2">
              <span className="text-accent" aria-hidden>02</span> The agent
              searches every board you care about
            </li>
            <li className="flex gap-2">
              <span className="text-accent" aria-hidden>03</span> Get matched
              roles, tailored resumes, ATS scores
            </li>
          </ul>
        </div>
        <p className="font-mono text-xs text-sky-200">
          free tiers only · no credit card · you own your data
        </p>
      </section>

      {/* Right: sign-in */}
      <section className="flex items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-sm space-y-6">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div>
            <h2 className="text-xl font-semibold text-ink">Sign in</h2>
            <p className="text-sm text-muted-ink mt-1">
              New here? Signing in creates your account automatically.
            </p>
          </div>
          <Suspense fallback={null}>
            <LoginForm />
          </Suspense>
        </div>
      </section>
    </main>
  );
}
