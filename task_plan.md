# JobPilot task plan

Repo: https://github.com/Youngmaster0304/Job-Pilot
Rules: free tiers only · evals before optimization · report real numbers · stop after each phase for approval.

## Phase 1 — data, search, eval set

| Task | Status |
|---|---|
| Scaffold + typed config + JSON logging | done |
| Postgres schema (jobs, FTS, pgvector HNSW, cache, usage, eval_runs) | done |
| Board discovery (`scripts/validate_boards.py`) | done — 83 valid boards |
| Connectors: Greenhouse, Lever, Ashby, HN, Adzuna | done (Adzuna blocked: no app_id) |
| Worldwide connectors: SmartRecruiters, Remotive, RemoteOK, Himalayas, Arbeitnow, Jobicy | done |
| Location coverage: `GET /locations`, country/city filters | done |
| Resume tailoring: parse, ATS gap score, grounded rewrite, DOCX | done |
| Normalization: seniority, skills, remote, country, content_hash | done |
| Upsert with hash-based re-embed contract | done |
| Local embeddings (fastembed bge-small, 384d) | done |
| Hybrid retrieval (FTS + dense + RRF + filters) | done |
| FastAPI: /search /jobs /stats /health /ready | done |
| Tests (unit + DB integration) | done — 26 passed, 5 skipped |
| Golden set draft (60 queries, flagged) | pending data |
| Retrieval eval (nDCG@10, Recall, MRR) | pending golden |
| Docker compose (api + db) | done, needs build check |
| GitHub remote + push | done (main) |

## Decisions
- No Redis: cache in Postgres `llm_cache` (per AGENTS.md).
- Embeddings: fastembed ONNX (same bge-small weights, lower RAM).
- Python 3.11 in Docker, 3.13 local.
- `ts_rank_cd` labelled "FTS", not "BM25".
- LLM keys absent -> golden set uses `heuristic_fallback`, explicitly flagged.

## Phase 2 — rerank + grounded explanations (blocked on Phase 1 approval)
## Phase 3 — agent, memory, recommender
## Phase 4 — freshness, production, launch
