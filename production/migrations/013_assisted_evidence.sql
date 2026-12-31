-- Historical rows lack verified attribution. Leave their evidence null.
alter table consent_log add column evidence text check (evidence in ('in_person','verified_call'));
alter table events add column evidence text check (evidence in ('in_person','verified_call'));
