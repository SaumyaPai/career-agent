-- Phase 1: profiles, resumes and job tracks. Every statement is safe to re-run.
-- Each row belongs to one user (auth.users). Row-level security lets a signed-in
-- user touch only their own rows; the backend's service connection bypasses RLS
-- and always filters by user_id itself.

create or replace function public.set_updated_at() returns trigger
language plpgsql as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

-- One profile per user, built from their latest resume and editable by them.
create table if not exists public.profiles (
    user_id uuid primary key references auth.users (id) on delete cascade,
    full_name text,
    headline text,
    years_experience numeric(4, 1),
    skills text[] not null default '{}',
    experience jsonb not null default '[]',
    projects jsonb not null default '[]',
    education jsonb not null default '[]',
    certifications text[] not null default '{}',
    anonymised_summary text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Each upload is a new version. Only extracted text is kept, not the file.
create table if not exists public.resumes (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    version integer not null check (version > 0),
    source_filename text not null,
    source_type text not null check (source_type in ('pdf', 'docx')),
    raw_text text not null,
    sections jsonb not null default '{}',
    created_at timestamptz not null default now(),
    unique (user_id, version)
);

-- A job track: one role a user is targeting, copied from a preset or custom.
create table if not exists public.tracks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    preset_slug text,
    name text not null check (length(trim(name)) > 0),
    title_synonyms text[] not null check (cardinality(title_synonyms) > 0),
    keywords text[] not null check (cardinality(keywords) > 0),
    fit_rubric text[] not null default '{}',
    learning_topics text[] not null default '{}',
    post_pillars text[] not null default '{}',
    interview_topics text[] not null default '{}',
    cities text[] not null default '{}',
    remote_ok boolean not null default true,
    industries text[] not null default '{}',
    min_years integer not null default 0 check (min_years >= 0),
    max_years integer not null default 2 check (max_years >= min_years),
    priority integer not null default 1 check (priority between 1 and 3),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists resumes_user_version_idx on public.resumes (user_id, version desc);
create index if not exists tracks_user_idx on public.tracks (user_id);

-- At most 3 active tracks per user (the API checks too; this is the backstop).
create or replace function public.enforce_active_track_limit() returns trigger
language plpgsql as $$
begin
    if new.active and (
        select count(*) from public.tracks
        where user_id = new.user_id and active and id <> new.id
    ) >= 3 then
        raise exception 'A user can have at most 3 active tracks'
            using errcode = 'check_violation';
    end if;
    return new;
end;
$$;

drop trigger if exists tracks_active_limit on public.tracks;
create trigger tracks_active_limit before insert or update on public.tracks
    for each row execute function public.enforce_active_track_limit();

drop trigger if exists profiles_updated_at on public.profiles;
create trigger profiles_updated_at before update on public.profiles
    for each row execute function public.set_updated_at();

drop trigger if exists tracks_updated_at on public.tracks;
create trigger tracks_updated_at before update on public.tracks
    for each row execute function public.set_updated_at();

-- Row-level security: owners only.
alter table public.profiles enable row level security;
alter table public.resumes enable row level security;
alter table public.tracks enable row level security;

drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists "own resumes" on public.resumes;
create policy "own resumes" on public.resumes for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists "own tracks" on public.tracks;
create policy "own tracks" on public.tracks for all to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());

insert into public.app_meta (key, value)
values ('schema_version', '20261222000000')
on conflict (key) do update set value = excluded.value, updated_at = now();
