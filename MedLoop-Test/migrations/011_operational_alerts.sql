create table operational_alerts(
 id text primary key,
 attempted timestamptz not null,
 accepted timestamptz
);
