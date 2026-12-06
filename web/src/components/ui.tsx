import Link from "next/link";
import type { ReactNode } from "react";

/** Flat-design primitives: 1px borders, no shadows, 150-200ms transitions. */

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "accent" | "ghost" | "danger";
}) {
  const styles = {
    primary:
      "bg-primary text-white border border-primary hover:bg-primary-deep",
    accent:
      "bg-accent text-black border border-accent hover:brightness-95",
    ghost:
      "bg-card text-ink border border-line hover:border-primary hover:text-primary",
    danger:
      "bg-danger text-white border border-danger hover:brightness-90",
  }[variant];
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors duration-150 ease-out disabled:opacity-50 disabled:pointer-events-none ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-lg border border-line bg-card p-6 transition-colors duration-150 ${className}`}
    >
      {children}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="block text-sm font-medium text-ink mb-1.5">{label}</span>
      {children}
      {hint ? (
        <span className="block mt-1.5 text-xs text-muted-ink">
          {hint}
        </span>
      ) : null}
    </label>
  );
}

export const inputClass =
  "w-full rounded-md border border-line bg-card px-3.5 py-2.5 text-sm text-ink " +
  "placeholder:text-slate-400 transition-colors duration-150 " +
  "focus:border-primary focus:outline-none focus-visible:outline-2 focus-visible:outline-primary";

export function Banner({
  tone = "info",
  children,
}: {
  tone?: "info" | "warn" | "danger";
  children: ReactNode;
}) {
  const styles = {
    info: "border-primary bg-sky-50 text-primary-deep",
    warn: "border-amber-400 bg-amber-50 text-amber-900",
    danger: "border-danger bg-red-50 text-danger",
  }[tone];
  return (
    <div
      role="status"
      className={`rounded-md border px-4 py-3 text-sm ${styles}`}
    >
      {children}
    </div>
  );
}

export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link
      href={href}
      className="font-mono font-semibold tracking-tight text-lg text-primary-deep hover:text-primary transition-colors duration-150"
    >
      Job<span className="text-accent">Pilot</span>
      <span aria-hidden className="text-accent">
        _
      </span>
    </Link>
  );
}
