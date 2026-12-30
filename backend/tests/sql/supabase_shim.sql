-- Minimal stand-in for what Supabase provides, so migrations run on plain Postgres
-- in tests and CI: the auth schema, auth.users, auth.uid(), and the API roles.
create schema if not exists auth;

create table if not exists auth.users (
    id uuid primary key,
    email text,
    -- clock_timestamp: rows added in one statement still get increasing times, as in Supabase
    created_at timestamptz not null default clock_timestamp()
);

create or replace function auth.uid() returns uuid
language sql stable as $$
    select coalesce(
        nullif(current_setting('request.jwt.claim.sub', true), ''),
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'
    )::uuid
$$;

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin;
    end if;
end
$$;

grant usage on schema public, auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
alter default privileges in schema public
    grant select, insert, update, delete on tables to anon, authenticated;
