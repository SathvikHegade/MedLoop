create table backup_runs (
 id uuid primary key,
 started timestamptz not null default now(),
 completed timestamptz,
 state text not null check(state in ('running','complete','failed')),
 archive_sha text,
 archive_bytes bigint check(archive_bytes>0),
 check((state='complete')=(archive_sha is not null and completed is not null))
);
create index latest_backup on backup_runs(completed desc) where state='complete';
