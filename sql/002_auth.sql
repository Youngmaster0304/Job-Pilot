-- Phase A: authentication and privacy. Idempotent: safe to re-run.
-- Runs on plain Postgres (docker/CI) and on Supabase. Never overwrites
-- Supabase's own auth functions.

-- ---------------------------------------------------------------------------
-- auth.uid() fallback.
-- Supabase defines auth.uid() already (reads request.jwt.claim.sub). On plain
-- Postgres we create the same function so policies behave identically in
-- docker/CI and in tests. Same semantics, never replaced if present.
-- ---------------------------------------------------------------------------
do $stub$
begin
  if to_regprocedure('auth.uid()') is null then
    create schema if not exists auth;
    execute $fn$
      create function auth.uid() returns uuid
      language sql stable
      as $inner$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $inner$
    $fn$;
  end if;
end
$stub$;

-- ---------------------------------------------------------------------------
-- profiles: link to the Supabase auth user.
-- profiles.id stays the surrogate key (feedback_events/threads reference it).
-- ---------------------------------------------------------------------------
alter table profiles add column if not exists user_id uuid;
create unique index if not exists profiles_user_id_idx on profiles (user_id);

-- ---------------------------------------------------------------------------
-- user-owned tables required by Phase A
-- ---------------------------------------------------------------------------
create table if not exists saved_jobs (
  user_id    uuid not null,
  job_id     text not null references jobs(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (user_id, job_id)
);
create index if not exists saved_jobs_user_idx on saved_jobs (user_id, created_at desc);

create table if not exists alert_settings (
  user_id           uuid primary key,
  enabled           boolean not null default false,
  frequency         text not null default 'weekly',
  min_score         real not null default 0.6,
  unsubscribe_token uuid not null unique default gen_random_uuid(),
  last_sent_at      timestamptz,
  updated_at        timestamptz not null default now(),
  constraint alert_settings_frequency_chk check (frequency in ('daily', 'weekly')),
  constraint alert_settings_min_score_chk check (min_score >= 0 and min_score <= 1)
);

create table if not exists notification_preferences (
  user_id   uuid not null,
  channel   text not null,
  enabled   boolean not null default false,
  frequency text not null default 'weekly',
  primary key (user_id, channel),
  constraint notification_preferences_channel_chk check (channel in ('email', 'telegram', 'push')),
  constraint notification_preferences_frequency_chk check (frequency in ('daily', 'weekly'))
);

create table if not exists resume_versions (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null,
  job_id      text references jobs(id) on delete set null,
  base_bank   jsonb not null default '{}'::jsonb,
  tailored    jsonb not null default '{}'::jsonb,
  gap_report  jsonb not null default '{}'::jsonb,
  status      text not null default 'draft',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint resume_versions_status_chk check (status in ('draft', 'accepted', 'exported'))
);
create index if not exists resume_versions_user_idx on resume_versions (user_id, created_at desc);

create table if not exists applications (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null,
  job_id     text not null references jobs(id) on delete cascade,
  status     text not null default 'saved',
  notes      text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, job_id),
  constraint applications_status_chk
    check (status in ('saved', 'tailored', 'applied', 'interview', 'offer', 'rejected'))
);
create index if not exists applications_user_idx on applications (user_id, updated_at desc);

-- feedback/threads were keyed by profile_id only; add user_id so RLS can be a
-- plain predicate (legacy anonymous rows keep user_id NULL and stay invisible
-- to everyone but service-role queries).
alter table feedback_events add column if not exists user_id uuid;
alter table threads         add column if not exists user_id uuid;
create index if not exists feedback_events_user_idx on feedback_events (user_id, created_at desc);
create index if not exists threads_user_idx on threads (user_id);

-- ---------------------------------------------------------------------------
-- Row Level Security: user_id = auth.uid() on every user-owned table.
-- The API enforces ownership in SQL too (defense in depth); RLS protects any
-- other path (Supabase PostgREST, direct psql with a JWT claim).
-- ---------------------------------------------------------------------------
alter table profiles                 enable row level security;
alter table saved_jobs               enable row level security;
alter table feedback_events          enable row level security;
alter table threads                  enable row level security;
alter table messages                 enable row level security;
alter table alert_settings           enable row level security;
alter table notification_preferences enable row level security;
alter table resume_versions          enable row level security;
alter table applications             enable row level security;

do $rls$
declare
  t text;
begin
  foreach t in array array[
    'profiles', 'saved_jobs', 'feedback_events', 'threads', 'alert_settings',
    'notification_preferences', 'resume_versions', 'applications'
  ]
  loop
    if not exists (
      select 1 from pg_policies
      where schemaname = 'public' and policyname = t || '_own'
    ) then
      execute format(
        'create policy %I on public.%I for all '
        'using (user_id = auth.uid()) with check (user_id = auth.uid())',
        t || '_own', t
      );
    end if;
  end loop;

  -- messages are owned through their thread.
  if not exists (
    select 1 from pg_policies
    where schemaname = 'public' and policyname = 'messages_own'
  ) then
    create policy messages_own on public.messages for all
      using (
        exists (
          select 1 from public.threads t
          where t.id = messages.thread_id and t.user_id = auth.uid()
        )
      )
      with check (
        exists (
          select 1 from public.threads t
          where t.id = messages.thread_id and t.user_id = auth.uid()
        )
      );
  end if;
end
$rls$;
