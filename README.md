# JobPilot

Agentic job search and recommendation for **AI/ML/software internships and entry-level roles for Indian students**.
Hybrid retrieval (Postgres FTS + pgvector), local embeddings, and an LLM layer on free-tier providers only.

**Phase 1 status:** data pipeline, hybrid search, draft eval set, retrieval eval, Docker.

---

## Architecture (Phase 1)

```
                 ┌──────────────────────────────────────────────┐
                 │  Public JSON APIs (no scraping)              │
                 │  Greenhouse · Lever · Ashby · HN (Algolia)    │
                 │  Adzuna India (keys required)                │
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
                   └──────────── RRF(k=60) ──────┘
                                     │
                              FastAPI /search
                                     │
                              eval/ (nDCG@10, Recall, MRR)
```

Local models: `BAAI/bge-small-en-v1.5` via fastembed (ONNX, 384-dim, CPU).
LLM gateway: `groq → gemini → nvidia → openrouter` (OpenAI-compatible, failover on 429/5xx/timeout, Postgres response cache, per-provider daily token budget).

## Quick start

```bash
cp .env.example .env          # fill keys you have; none are required for Phase 1 retrieval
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
curl "http://localhost:8000/search?q=python%20ml%20internship&country=IN&k=10&debug=true"
curl "http://localhost:8000/stats"
```

Eval:

```bash
python -m eval.generate_golden --jobs 120 --max-queries 60
python -m eval.run_retrieval_eval
```

Docker (API + DB):

```bash
docker compose up -d --build
curl http://localhost:8000/ready
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | liveness |
| `GET /ready` | DB reachable + at least one embedded job |
| `GET /search?q=&k=&mode=&country=&remote=&seniority=&posted_within_days=` | hybrid search (`mode=fts\|dense\|hybrid` for debugging) |
| `GET /jobs/{id}` | full normalized job |
| `GET /stats` | counts by source/seniority/shortfall |

## Data sources and terms

| Source | Endpoint | Auth | Notes |
|---|---|---|---|
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | none | public board API |
| Lever | `api.lever.co/v0/postings/{token}?mode=json` | none | public postings API |
| Ashby | `api.ashbyhq.com/posting-api/job-board/{token}` | none | public job board API |
| HN Who's Hiring | `hn.algolia.com/api/v1` | none | public Algolia mirror; heuristic parsing |
| Adzuna India | `api.adzuna.com/v1/api/jobs/in/search/{page}` | free app_id/key | skipped when keys absent |

No scraping of LinkedIn, Naukri, Internshala or any site that forbids it. Board tokens are discovered by probing public endpoints (`scripts/validate_boards.py`), not hardcoded guesses.

## Eval

<!-- PHASE1_METRICS -->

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
