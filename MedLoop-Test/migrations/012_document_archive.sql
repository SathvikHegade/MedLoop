-- PostgreSQL remains authoritative. Remote archival runs after the upload commits.
create table document_archive_jobs (
 tenant text not null,
 patient integer not null,
 version integer not null,
 state text not null default 'queued' check(state in ('queued','leased','retry','complete','failed')),
 attempts integer not null default 0 check(attempts between 0 and 5),
 lease uuid,
 lease_until timestamptz,
 due timestamptz not null default now(),
 completed timestamptz,
 original_key text,
 preview_key text,
 original_hash text,
 preview_hash text,
 primary key(patient,version),
 foreign key(tenant,patient) references patients(tenant,id),
 foreign key(patient,version) references documents(patient,version),
 check(state!='complete' or (completed is not null and original_key is not null
  and preview_key is not null and original_hash is not null and preview_hash is not null))
);
create index document_archive_due on document_archive_jobs(due,patient,version)
 where state in ('queued','retry','leased');
