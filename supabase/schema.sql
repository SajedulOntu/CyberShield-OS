-- CyberShield OS v0.5.1. Run once in your project's SQL Editor.
-- Private, append-only records; repeat runs are safe.
begin;
create table if not exists public.cybershield_records (
    owner_id uuid not null references auth.users(id) on delete cascade,
    record_id uuid not null,
    created_at timestamptz not null,
    kind text not null check (kind in ('file','pipe','mmap','sync','workers','shared','collector','event_summary','io_study','governor')),
    version text not null check (length(version) between 1 and 20),
    payload jsonb not null check (jsonb_typeof(payload) = 'object' and octet_length(payload::text) <= 65536),
    received_at timestamptz not null default now(),
    primary key (owner_id, record_id)
);
alter table public.cybershield_records enable row level security;
revoke all on public.cybershield_records from public, anon, authenticated;
grant select, insert on public.cybershield_records to authenticated;
drop policy if exists cybershield_select_own on public.cybershield_records;
create policy cybershield_select_own on public.cybershield_records
    for select to authenticated using ((select auth.uid()) = owner_id);
drop policy if exists cybershield_insert_own on public.cybershield_records;
create policy cybershield_insert_own on public.cybershield_records
    for insert to authenticated with check ((select auth.uid()) = owner_id);
create index if not exists cybershield_records_owner_time on public.cybershield_records(owner_id, created_at desc);
commit;
