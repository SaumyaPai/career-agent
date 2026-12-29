-- Phase 3: Jobs and tracker. Re-runnable.

-- Job posts from public sources, shared by all users (no personal data here).
create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    -- Same role from two sources gets the same fingerprint: company + title + city.
    fingerprint text not null unique,
    title text not null check (char_length(title) between 1 and 200),
    company text not null check (char_length(company) <= 120),
    location text check (char_length(location) <= 200),
    city text check (char_length(city) <= 60),
    remote boolean not null default false,
    description text check (char_length(description) <= 30000),
    url text check (char_length(url) <= 1000),
    posted_at timestamptz,
    employment_type text check (char_length(employment_type) <= 40),
    salary text check (char_length(salary) <= 80),
    min_years numeric(4, 1),
    seniority text check (seniority in ('intern', 'entry', 'mid', 'senior', 'lead')),
    -- [{"source": "adzuna", "id": "123", "url": "..."}]
    sources jsonb not null default '[]'::jsonb,
    first_seen timestamptz not null default now(),
    last_seen timestamptz not null default now()
);

create index if not exists jobs_posted_idx on public.jobs (posted_at desc);

alter table public.jobs enable row level security;
drop policy if exists "signed-in users read jobs" on public.jobs;
create policy "signed-in users read jobs" on public.jobs for select to authenticated using (true);

-- How well a job fits one of a user's tracks.
create table if not exists public.job_matches (
    user_id uuid not null references auth.users (id) on delete cascade,
    job_id uuid not null references public.jobs (id) on delete cascade,
    track_id uuid not null references public.tracks (id) on delete cascade,
    rule_score smallint not null check (rule_score between 0 and 100),
    ai_score smallint check (ai_score between 0 and 100),
    reasons jsonb not null default '[]'::jsonb,
    gaps jsonb not null default '[]'::jsonb,
    hidden boolean not null default false,
    matched_at timestamptz not null default now(),
    primary key (user_id, job_id, track_id)
);

create index if not exists job_matches_user_idx on public.job_matches (user_id, matched_at desc);

alter table public.job_matches enable row level security;
drop policy if exists "own job matches" on public.job_matches;
create policy "own job matches" on public.job_matches for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

-- The tracker: one row per job a user saved or applied to.
create table if not exists public.applications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    job_id uuid not null references public.jobs (id) on delete cascade,
    track_id uuid references public.tracks (id) on delete set null,
    status text not null default 'saved'
        check (status in ('saved', 'applied', 'referral', 'interview', 'offer', 'rejected')),
    notes text check (char_length(notes) <= 4000),
    follow_up date,
    resume_version_id uuid references public.resume_versions (id) on delete set null,
    applied_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, job_id)
);

create index if not exists applications_user_idx on public.applications (user_id, updated_at desc);

drop trigger if exists applications_updated_at on public.applications;
create trigger applications_updated_at before update on public.applications
    for each row execute function public.set_updated_at();

alter table public.applications enable row level security;
drop policy if exists "own applications" on public.applications;
create policy "own applications" on public.applications for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Companies whose public career boards (Greenhouse, Lever, Ashby) are checked.
create table if not exists public.watchlist (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    company text not null check (char_length(company) between 1 and 120),
    ats text not null check (ats in ('greenhouse', 'lever', 'ashby')),
    slug text not null check (slug ~ '^[A-Za-z0-9._-]{1,80}$'),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    unique (user_id, ats, slug)
);

alter table public.watchlist enable row level security;
drop policy if exists "own watchlist" on public.watchlist;
create policy "own watchlist" on public.watchlist for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Each refresh: when it ran and what each source returned (counts and errors, no secrets).
create table if not exists public.job_runs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    stats jsonb not null default '{}'::jsonb
);

create index if not exists job_runs_user_idx on public.job_runs (user_id, started_at desc);

alter table public.job_runs enable row level security;
drop policy if exists "own job runs" on public.job_runs;
create policy "own job runs" on public.job_runs for select to authenticated
    using (user_id = auth.uid());

-- When the starter company list was added, so removing every company doesn't bring it back.
create table if not exists public.job_settings (
    user_id uuid primary key references auth.users (id) on delete cascade,
    watchlist_seeded_at timestamptz
);

alter table public.job_settings enable row level security;
drop policy if exists "own job settings" on public.job_settings;
create policy "own job settings" on public.job_settings for select to authenticated
    using (user_id = auth.uid());

insert into public.app_meta (key, value)
values ('schema_version', '20261226000000')
on conflict (key) do update set value = excluded.value, updated_at = now();
