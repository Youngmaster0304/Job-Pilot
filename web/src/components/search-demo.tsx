"use client";

import { useState } from "react";
import { Search, Loader2, ExternalLink } from "lucide-react";
import { api, type SearchResult } from "@/lib/api";
import { Button, Card, inputClass } from "@/components/ui";

/** Live hybrid-search demo against the public /search API (no auth needed). */
export function SearchDemo({ initialQuery = "" }: { initialQuery?: string }) {
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [took, setTook] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  async function run(e?: React.FormEvent) {
    e?.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.search({ q: query.trim(), k: "8" });
      setResults(data.results);
      setTook(data.took_ms ?? null);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "search failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={run} className="flex gap-2">
        <div className="relative flex-1">
          <Search
            className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-ink"
            aria-hidden
          />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="python ML internship, remote, entry level…"
            aria-label="Search jobs"
            className={`${inputClass} pl-9`}
          />
        </div>
        <Button type="submit" disabled={loading}>
          {loading ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          ) : null}
          Search
        </Button>
      </form>

      {error ? (
        <p className="text-sm text-danger" role="alert">
          {error}
        </p>
      ) : null}

      {searched && !loading && results.length === 0 && !error ? (
        <p className="text-sm text-muted-ink">No matches for that query.</p>
      ) : null}

      {results.length > 0 ? (
        <div className="space-y-3">
          <p className="font-mono text-xs text-muted-ink">
            {results.length} results{took !== null ? ` · ${took.toFixed(0)} ms` : ""}
          </p>
          <ul className="space-y-2.5">
            {results.map((job) => (
              <li key={job.id}>
                <a
                  href={job.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block group"
                >
                  <Card className="p-4 hover:border-primary">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="font-medium text-ink group-hover:text-primary transition-colors duration-150">
                          {job.title}
                        </p>
                        <p className="text-sm text-muted-ink">
                          {job.company}
                          {job.location ? ` · ${job.location}` : ""}
                          {job.remote ? " · remote" : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-mono text-xs px-1.5 py-0.5 border border-line rounded text-primary">
                          {job.score.toFixed(2)}
                        </span>
                        <ExternalLink
                          className="h-3.5 w-3.5 text-muted-ink group-hover:text-primary"
                          aria-hidden
                        />
                      </div>
                    </div>
                    {job.skills && job.skills.length > 0 ? (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {job.skills.slice(0, 6).map((skill) => (
                          <span
                            key={skill}
                            className="text-xs px-2 py-0.5 bg-muted rounded border border-line"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </Card>
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
