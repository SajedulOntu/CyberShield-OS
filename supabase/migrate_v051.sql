-- Optional: enable uploads of I/O research records in an existing v0.5 project.
-- Includes the known v0.6 governor kind for future compatibility.
-- Existing data, grants, and row-level security policies are unchanged.
begin;
alter table public.cybershield_records drop constraint if exists cybershield_records_kind_check;
alter table public.cybershield_records add constraint cybershield_records_kind_check
    check (kind in ('file','pipe','mmap','sync','workers','shared','collector','event_summary','io_study','governor'));
commit;
