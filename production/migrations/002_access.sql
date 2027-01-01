-- Upgrade in place. Preserve legacy bytes, orders, and checkpoints.
alter table staff add column enabled boolean not null default true,
 add unique(tenant,login,role);
alter table patients add unique(tenant,id),
 add column messaging boolean not null default false,
 add column invitation_until timestamptz,
 add column reusable_demo boolean not null default false,
 add column scanned_at timestamptz;
create table assignments(
 tenant text not null, patient integer not null, login text not null,
 role text not null, granted_by text not null, granted_at timestamptz default now(),
 primary key(patient,role),
 foreign key(tenant,patient) references patients(tenant,id),
 foreign key(tenant,login,role) references staff(tenant,login,role));
create index scoped_cases on assignments(login,tenant,patient);
create table consent_log(patient int references patients, actor text not null,
 notice int not null, choice text not null, messaging boolean not null, created timestamptz default now());
alter table documents add column decision text,add column reason text,add column decided_at timestamptz,
 add column original bytea, add column source_hash text,add column thread text;
update documents set thread='rx-'||patient||'-'||version;
alter table documents alter column thread set not null;
create table factors(login text references staff, hash text, primary key(login,hash));
create index order_state on orders(status,deadline);
create index patient_items on items(patient,version);
create table heartbeat(id int primary key, last_seen timestamptz not null);
create index directory on assignments(tenant,role,patient desc);
create table access_requests(id bigserial primary key,patient int references patients,kind text not null,
 created timestamptz default now(),resolved timestamptz);
alter table documents add column viewed_at timestamptz;
