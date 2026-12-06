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

## Phase A — authentication and privacy (approved, in progress)

| Task | Status |
|---|---|
| `sql/002_auth.sql`: profiles.user_id, alert_settings, notification_preferences, saved_jobs, resume_versions, applications + RLS (user_id = auth.uid()) | done — 14 tables, 9 policies verified |
| `app/api/auth.py`: `require_user` dependency (Supabase JWT via JWKS, ES256/RS256, HS256 fallback) | done |
| Protect routes: profile, saves, chat history, resume, alerts (search stays public) | done — /resume/* now require JWT; /search stays public |
| `POST /auth/merge-anonymous`, `DELETE /me`, alert settings endpoints | done — /me, /me/alerts, /me/notifications |
| Frontend `web/`: design system, Google OAuth (openid/email/profile only) + magic link, login wall, settings page (alerts toggle, frequency, delete account) | done — Next 16 build passes, lint clean, prod server smoke-tested |
| Tests: JWT guards, RLS isolation (A vs B), DELETE /me completeness | done — 58 passed / 5 skipped / 0 failed incl. real-Supabase e2e (GoTrue→JWKS→/me) |
| Report real test output, stop for approval | done — reported, awaiting Phase B approval |

Notes:
- Local Supabase stack (Kong on :54321) is reachable: `tests/test_supabase_e2e.py`
  performs a real GoTrue signup, fetches the stack JWKS, and opens `/me` — 20/20
  auth+RLS+e2e tests pass with no skips.
- `.env` carries `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` (local dev values,
  gitignored). Google OAuth client id/secret are still unset — sign-in with
  Google returns a clear error until they are added to the Supabase project.
- Frontend stack: Next.js (App Router) on Vercel, Supabase auth via cookies.

## Phase 2 — rerank + grounded explanations (blocked on Phase 1 approval)
## Phase 3 — agent, memory, recommender
## Phase 4 — freshness, production, launch
