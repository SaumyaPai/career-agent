-- Phase 2: Resume studio. Re-runnable.

-- How the uploaded file is laid out (pages, two_column, tables, images), for ATS checks.
alter table public.resumes add column if not exists layout jsonb;

-- Editable resumes: one built from the profile, from scratch, or copied for a track or job.
create table if not exists public.resume_versions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    name text not null check (char_length(name) between 1 and 80),
    -- The version this one was copied from; changes are shown against it.
    parent_id uuid references public.resume_versions (id) on delete set null,
    track_id uuid references public.tracks (id) on delete set null,
    job_title text check (char_length(job_title) <= 120),
    company text check (char_length(company) <= 120),
    job_description text check (char_length(job_description) <= 20000),
    content jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists resume_versions_user_idx on public.resume_versions (user_id, updated_at desc);

drop trigger if exists resume_versions_updated_at on public.resume_versions;
create trigger resume_versions_updated_at before update on public.resume_versions
    for each row execute function public.set_updated_at();

alter table public.resume_versions enable row level security;

drop policy if exists "own resume versions" on public.resume_versions;
create policy "own resume versions" on public.resume_versions for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

insert into public.app_meta (key, value)
values ('schema_version', '20261223000000')
on conflict (key) do update set value = excluded.value, updated_at = now();
