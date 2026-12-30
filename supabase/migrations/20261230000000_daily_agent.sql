-- Phase 4: daily agent. Digest settings, phone push subscriptions, sent digests, invites,
-- server-only secrets and free-tier usage counters. Safe to run more than once.

-- When and how each person gets their morning digest.
create table if not exists public.notification_settings (
    user_id uuid primary key references auth.users (id) on delete cascade,
    digest_hour smallint not null default 7 check (digest_hour between 0 and 23),
    timezone text not null default 'Asia/Kolkata' check (char_length(timezone) <= 64),
    push_enabled boolean not null default true,
    email_enabled boolean not null default false,
    paused boolean not null default false,
    updated_at timestamptz not null default now()
);

drop trigger if exists notification_settings_updated_at on public.notification_settings;
create trigger notification_settings_updated_at before update on public.notification_settings
    for each row execute function public.set_updated_at();

alter table public.notification_settings enable row level security;
drop policy if exists "own notification settings" on public.notification_settings;
create policy "own notification settings" on public.notification_settings for select
    to authenticated using (user_id = auth.uid());

-- One row per phone or browser that turned on notifications.
create table if not exists public.push_subscriptions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    endpoint text not null unique check (char_length(endpoint) <= 1000),
    p256dh text not null check (char_length(p256dh) <= 200),
    auth text not null check (char_length(auth) <= 100),
    device text check (char_length(device) <= 120),
    created_at timestamptz not null default now(),
    last_sent_at timestamptz
);

create index if not exists push_subscriptions_user_idx on public.push_subscriptions (user_id);

alter table public.push_subscriptions enable row level security;
drop policy if exists "own push subscriptions" on public.push_subscriptions;
create policy "own push subscriptions" on public.push_subscriptions for select
    to authenticated using (user_id = auth.uid());

-- One digest per person per day (the day in their own time zone).
create table if not exists public.digests (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    digest_date date not null,
    content jsonb not null,
    sent jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    unique (user_id, digest_date)
);

alter table public.digests enable row level security;
drop policy if exists "own digests" on public.digests;
create policy "own digests" on public.digests for select to authenticated
    using (user_id = auth.uid());

-- A job goes into one digest only.
alter table public.job_matches add column if not exists digested_at timestamptz;

-- Invite codes for friends.
create table if not exists public.invites (
    code text primary key check (code ~ '^[A-Z0-9]{6,16}$'),
    created_by uuid not null references auth.users (id) on delete cascade,
    note text check (char_length(note) <= 80),
    used_by uuid unique references auth.users (id) on delete set null,
    used_at timestamptz,
    created_at timestamptz not null default now()
);

alter table public.invites enable row level security;
drop policy if exists "own invites" on public.invites;
create policy "own invites" on public.invites for select to authenticated
    using (created_by = auth.uid());

-- Values only the server reads (the push signing key). No policies: nobody else can read it.
create table if not exists public.app_secrets (
    key text primary key,
    value text not null,
    created_at timestamptz not null default now()
);

alter table public.app_secrets enable row level security;
revoke all on public.app_secrets from anon, authenticated;

-- Calls to limited free APIs per day, shared by everyone (e.g. JSearch's monthly cap).
create table if not exists public.source_usage (
    source text not null,
    day date not null,
    calls integer not null default 0,
    primary key (source, day)
);

alter table public.source_usage enable row level security;
revoke all on public.source_usage from anon, authenticated;

-- Each scheduled run: who was due and what happened (no personal data).
create table if not exists public.agent_runs (
    id uuid primary key default gen_random_uuid(),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    stats jsonb not null default '{}'::jsonb
);

alter table public.agent_runs enable row level security;
revoke all on public.agent_runs from anon, authenticated;

insert into public.app_meta (key, value)
values ('schema_version', '20261230000000')
on conflict (key) do update set value = excluded.value, updated_at = now();
