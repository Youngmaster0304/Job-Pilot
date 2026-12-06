"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Public corpus stats (no auth). Renders nothing if the API is down. */
export function StatsStrip() {
  const [totals, setTotals] = useState<Record<string, number> | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .stats()
      .then((data) => {
        if (!cancelled) setTotals(data.totals);
      })
      .catch(() => {
        /* stats are decorative; ignore */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!totals) return null;

  const items = [
    { label: "open roles", value: totals.open_jobs ?? 0 },
    { label: "embedded", value: totals.embedded_jobs ?? totals.embedded ?? 0 },
    { label: "entry/intern", value: totals.early_career ?? 0 },
    { label: "remote", value: totals.remote_jobs ?? 0 },
  ];

  return (
    <dl className="grid grid-cols-2 sm:grid-cols-4 gap-px bg-line border border-line rounded-lg overflow-hidden">
      {items.map((item) => (
        <div key={item.label} className="bg-card px-4 py-3.5">
          <dt className="text-xs text-muted-ink">{item.label}</dt>
          <dd className="font-mono text-xl font-semibold text-primary-deep">
            {item.value.toLocaleString()}
          </dd>
        </div>
      ))}
    </dl>
  );
}
