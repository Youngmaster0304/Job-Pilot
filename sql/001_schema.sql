-- JobPilot schema, Phase 1.
-- Idempotent: safe to re-run. Later phases extend this file set.

create extension if not exists vector;

create table if not exists jobs (
  id            text primary key,                    -- "source:external_id"
  source        text not null,
  external_id   text not null,
  title         text not null,
  company       text not null,
  location      text,
  country       text,                                -- 'IN' | 'REMOTE' | ISO-ish | null
  remote        boolean not null default false,
  seniority     text not null default 'unknown',     -- intern|entry|mid|senior|unknown
  skills        text[] not null default '{}',
  description   text not null,
  url           text not null,
  posted_at     timestamptz,
  status        text not null default 'open',        -- open|closed
  content_hash  text not null,
  first_seen    timestamptz not null default now(),
  last_seen     timestamptz not null default now(),
  embedding     vector(384),
  fts tsvector generated always as (
    setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
    setweight(to_tsvector('english', coalesce(company, '')), 'B') ||
    setweight(to_tsvector('english', coalesce(description, '')), 'C')
  ) stored,
  constraint jobs_seniority_chk check (seniority in ('intern','entry','mid','senior','unknown')),
  constraint jobs_status_chk check (status in ('open','closed'))
);

create index if not exists jobs_fts_idx      on jobs using gin (fts);
create index if not exists jobs_embed_idx    on jobs using hnsw (embedding vector_cosine_ops);
create index if not exists jobs_filter_idx   on jobs (status, seniority, remote);
create index if not exists jobs_country_idx  on jobs (country, status);
create unique index if not exists jobs_source_ext_idx on jobs (source, external_id);
create index if not exists jobs_hash_idx     on jobs (content_hash);
create index if not exists jobs_posted_idx   on jobs (posted_at desc nulls last);

create table if not exists ingestion_runs (
  id           bigserial primary key,
  source       text not null,
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  fetched      int not null default 0,
  inserted     int not null default 0,
  updated      int not null default 0,
  unchanged    int not null default 0,
  skipped      int not null default 0,
  errors       int not null default 0,
  notes        text
);

create table if not exists llm_cache (
  key                text primary key,              -- sha256(model + messages + params)
  response           jsonb not null,
  provider           text,
  model              text,
  prompt_tokens      int not null default 0,
  completion_tokens  int not null default 0,
  created_at         timestamptz not null default now()
);

create table if not exists provider_usage (
  usage_date  date not null,
  provider    text not null,
  calls       int not null default 0,
  tokens      int not null default 0,
  failures    int not null default 0,
  primary key (usage_date, provider)
);

-- Phase 3 tables are declared now so migrations stay in one place.
create table if not exists profiles (
  id            uuid primary key,
  display_name  text,
  skills        text[] not null default '{}',
  target_roles  text[] not null default '{}',
  locations     text[] not null default '{}',
  preferences   jsonb not null default '{}'::jsonb,
  resume_text   text,
  embedding     vector(384),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create table if not exists feedback_events (
  id          bigserial primary key,
  profile_id  uuid not null,
  job_id      text not null references jobs(id) on delete cascade,
  type        text not null,   -- impression|click|save|reject|thumb_up|thumb_down
  reason      text,
  created_at  timestamptz not null default now()
);
create index if not exists feedback_profile_idx on feedback_events (profile_id, created_at desc);
create index if not exists feedback_job_idx on feedback_events (job_id);

create table if not exists threads (
  id          uuid primary key,
  profile_id  uuid,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists messages (
  id          bigserial primary key,
  thread_id   uuid not null references threads(id) on delete cascade,
  role        text not null,
  content     jsonb not null,
  created_at  timestamptz not null default now()
);
create index if not exists messages_thread_idx on messages (thread_id, created_at);

create table if not exists eval_runs (
  id          bigserial primary key,
  kind        text not null,             -- retrieval|judge|agent
  git_sha     text,
  golden_set  text,
  metrics     jsonb not null,
  details     jsonb,
  created_at  timestamptz not null default now()
);
