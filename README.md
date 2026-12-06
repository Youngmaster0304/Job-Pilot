# JobPilot

Agentic job search and recommendation for **AI/ML/software internships and entry-level roles for Indian students**.
Hybrid retrieval (Postgres FTS + pgvector), local embeddings, and an LLM layer on free-tier providers only.

**Phase 1 status:** data pipeline, hybrid search, draft eval set, retrieval eval, Docker.

---

## Architecture (Phase 1)

```
                 ┌──────────────────────────────────────────────┐
                 │  Public JSON APIs (no scraping)              │
                 │  Greenhouse · Lever · Ashby · SmartRecruiters │
                 │  HN · Remotive · RemoteOK · Himalayas        │
                 │  Arbeitnow · Jobicy · Adzuna (keys required) │
                 └───────────────────┬──────────────────────────┘
                                     │ fetch + normalize
                                     ▼
   ┌─────────────────────────────────────────────────────────────┐
   │ Postgres 16 + pgvector                                       │
   │  jobs(fts tsvector A/B/C, embedding vector(384), content_hash)│
   │  ingestion_runs · llm_cache · provider_usage · eval_runs      │
   └───────────────┬─────────────────────────────┬───────────────┘
                   │                             │
        FTS top-100 (ts_rank_cd)      dense top-100 (cosine)
                   └──── weighted RRF(k=60) ─────┘
                         fts=0.25 dense=1.0
                                     │
                              FastAPI /search
                                     │
                              eval/ (nDCG@10, Recall, MRR)
```

Local models: `BAAI/bge-small-en-v1.5` via fastembed (ONNX, 384-dim, CPU).
LLM gateway: `openrouter → nvidia → gemini → groq` (OpenAI-compatible, failover on 429/5xx/timeout/empty completion, Postgres response cache, per-provider daily token budget). Active free models are set in `.env`; provider lists change, so `.env.example` carries known-good defaults.

## Quick start

```bash
cp .env.example .env          # fill keys you have; none are required for Phase 1 retrieval
# Optional: keys are kept outside the repo in ~/.secrets/api-keys-secret-file.env
python scripts/sync_secrets.py
docker compose up -d db
python -m venv .venv && .venv/Scripts/activate     # Windows; use source .venv/bin/activate on Linux
pip install -r requirements.txt

python scripts/db_check.py                        # applies sql/*.sql
python scripts/validate_boards.py --write         # probe public boards, write config/boards.yaml
python -m app.ingestion.run --source all          # fetch + normalize + upsert
python -m app.embeddings                          # embed jobs missing vectors (resumable)

uvicorn app.api.main:app --reload                 # http://localhost:8000/docs
```

Search:

```bash
curl "http://localhost:8011/search?q=python%20ml%20internship&country=IN&k=10&debug=true"
curl "http://localhost:8011/stats"
```

Eval:

```bash
python -m eval.generate_golden --jobs 120 --max-queries 60
python -m eval.run_retrieval_eval
```

Docker (API + DB):

```bash
docker compose up -d --build
curl http://localhost:8011/ready
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | liveness |
| `GET /ready` | DB reachable + at least one embedded job |
| `GET /search?q=&k=&mode=&country=&remote=&seniority=&location=&posted_within_days=` | hybrid search (`mode=fts\|dense\|hybrid` for debugging) |
| `GET /jobs/{id}` | full normalized job |
| `GET /locations?country=&limit=` | countries and cities present in the corpus (for filter UIs) |
| `GET /stats` | counts by source/seniority/shortfall |
| `POST /resume/analyze` | ATS gap report for resume vs JD |
| `POST /resume/tailor` | grounded rewrite + before/after scores |

Search works worldwide by default: omit `country`/`location` for all countries,
pass `country=IN` for India, and `location=Bengaluru` (or any city substring) to
narrow to one city.

## Resume tailoring

Parses PDF/DOCX/TXT, scores skill + keyword coverage against a JD, and rewrites
bullets with a grounding check that rejects invented numbers, skills, or scope.

```bash
# analysis only, no LLM call
python -m app.resume.cli --resume me.pdf --job-id greenhouse:123 --no-llm

# full rewrite: prints JSON, writes DOCX + text
python -m app.resume.cli --resume me.pdf --job-id greenhouse:123 \
  --out tailored.docx --text-out tailored.txt --json-out result.json
```

The rewrite is conservative by design: unsupported lines stay unchanged and are
listed under `unsupported_claims`.

## Data sources and terms

| Source | Endpoint | Auth | Notes |
|---|---|---|---|
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | none | public board API |
| Lever | `api.lever.co/v0/postings/{token}?mode=json` | none | public postings API |
| Ashby | `api.ashbyhq.com/posting-api/job-board/{token}` | none | public job board API |
| HN Who's Hiring | `hn.algolia.com/api/v1` | none | public Algolia mirror; heuristic parsing |
| SmartRecruiters | `api.smartrecruiters.com/v1/companies/{company}/postings` | none | public postings API; per-company list + detail |
| Remotive | `remotive.com/api/remote-jobs` | none | remote, global |
| RemoteOK | `remoteok.com/api` | none | remote, global |
| Himalayas | `himalayas.app/jobs/api` | none | remote, global |
| Arbeitnow | `arbeitnow.com/api/job-board-api` | none | Europe-heavy |
| Jobicy | `jobicy.com/api/v2/remote-jobs` | none | remote, global |
| Adzuna India | `api.adzuna.com/v1/api/jobs/in/search/{page}` | free app_id/key | skipped when keys absent |

No scraping of LinkedIn, Naukri, Internshala or any site that forbids it. Board tokens are discovered by probing public endpoints (`scripts/validate_boards.py`), not hardcoded guesses.

## Eval

Measured on **2026-12-06** with 60 auto-drafted queries (labels are heuristic
and flagged `needs_review=true`; treat as provisional until human review).

Corpus: **14,253 jobs, all embedded** — Greenhouse 8,915 · Ashby 2,508 · Lever 1,509 ·
Arbeitnow 596 · SmartRecruiters 430 · HN 111 · RemoteOK 99 · Jobicy 50 ·
Himalayas 20 · Remotive 15. Coverage spans 40+ country labels: US 7,050 ·
(unlabelled 1,689) · India 906 · UK 785 · remote-only 549 · Canada 362 ·
Germany 358 · Singapore 307 · Ireland 306 · Japan 246 · France 221. 980 are
intern/entry level (39 India-located).

| mode | nDCG@10 | Recall@10 | Recall@50 | MRR | p50 ms | p95 ms |
|---|---|---|---|---|---|---|
| FTS (`ts_rank_cd`) | 0.1967 | 0.1311 | 0.1311 | 0.2895 | 10.1 | 991 |
| Dense (pgvector cosine) | 0.4125 | 0.3267 | 0.3267 | 0.4768 | 65.5 | 78 |
| **Hybrid (weighted RRF)** | **0.4279** | **0.3450** | **0.3450** | **0.4973** | 87 | 1031 |

Re-run on **2026-12-06** against the 14,253-job corpus (same 60 golden queries).
Scores are lower than the 11,676-job run (hybrid 0.4988) because 2,577 more
jobs act as distractors for the same labels — `scripts/check_golden_ids.py`
confirms all 1,025 judged ids (335 positive) are still present, so the drop is
competition, not lost judgments. The ordering FTS < dense < hybrid is unchanged.

What was measured, in order:
1. Equal-weight RRF: nDCG@10 0.3877 — **worse than dense**, because weak FTS
   candidates diluted the fusion.
2. Weight sweep (`scripts/sweep_fusion.py`): FTS 0.25 / dense 1.0 was the best
   stable setting, nDCG@10 0.4988 at candidate_k=100.
3. The `ORDER BY distance, id` tiebreak forced a sequential scan (~200 ms).
   Dropping it restored the HNSW index (~5 ms query time; dense p50 fell from
   ~270 ms to ~80 ms including query embedding).

Caveats: labels are pooled from FTS top-20 + dense top-20, so unjudged docs
count as 0; FTS p95 includes the prefix-OR fallback for stopword-only queries.
Full run: `eval/results/retrieval_20261206T090450Z.md`.

## Known limitations

See the Phase 1 report and [limitations](#limitations) below.

## Repo layout

```
app/            api · llm · retrieval · ingestion · embeddings
eval/           golden set, retrieval eval, metrics
scripts/        board validation, db check
sql/            schema migrations
tests/          unit + integration tests
worker/         (Phase 4)
```

## Limitations

- **Golden set is not final.** It is drafted automatically and flagged `needs_review=true`; relevance labels must be human-approved before metrics are treated as authoritative.
- `ts_rank_cd` is Postgres' BM25-style ranking, **not** true BM25; results are labelled "FTS" accordingly.
- India coverage depends on Adzuna keys and on which public boards hire in India; boards skew US/global-remote.
- HN postings are parsed heuristically; low-confidence comments are dropped.
- Adzuna free tier rate limits apply; the connector logs usage but does not yet implement a rolling quota guard.
- No Redis: LLM cache lives in Postgres (one less service to host); revisit if cache traffic grows.
