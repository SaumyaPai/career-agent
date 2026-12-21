-- Phase 0: base setup. Every statement is safe to re-run.

-- Supabase keeps extensions in their own schema; create it on plain Postgres too.
create schema if not exists extensions;

-- pgvector, used from Phase 3 for job and content embeddings.
create extension if not exists vector with schema extensions;

-- Small key-value table for app-wide settings, such as the schema version.
create table if not exists public.app_meta (
    key text primary key,
    value text not null,
    updated_at timestamptz not null default now()
);

-- Row-level security on, with no policies: only the backend's service role can read it.
alter table public.app_meta enable row level security;

insert into public.app_meta (key, value)
values ('schema_version', '20261221000000')
on conflict (key) do update set value = excluded.value, updated_at = now();
