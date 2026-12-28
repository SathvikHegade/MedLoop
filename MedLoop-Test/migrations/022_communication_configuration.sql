create table communication_profiles (
  tenant text primary key references organisations(name),
  account_sid text not null default '',
  messaging_service text not null default '',
  templates jsonb not null default '[]'::jsonb check(jsonb_typeof(templates)='array'),
  revision int not null default 1,
  changed_by text not null references staff(login),
  changed_at timestamptz not null default clock_timestamp()
);
