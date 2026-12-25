-- Legacy accounts retain local passwords, membership and existing factors.
alter table staff add column verified_email text unique,
 add column require_factor boolean not null default false;
create table staff_requests(
 id bigserial primary key, email text not null check(email=lower(email)),
 organisation text not null, state text not null default 'pending'
 check(state in ('pending','invited','rejected','revoked','active','failed')),
 login text unique, role text check(role in ('clinic','pharmacy','ops')),
 factor_hashes text[], created timestamptz not null default now(), reviewed timestamptz,
 unique(organisation,email));
create unique index one_membership on staff_requests(email) where state in ('invited','active');
create table account_grants(
 hash text primary key, login text not null, purpose text not null check(purpose in ('activate','reset')),
 application bigint references staff_requests, recipient_hash text not null,
 deadline timestamptz not null, consumed timestamptz, revoked timestamptz,
 check((purpose='activate')=(application is not null)));
create unique index account_current on account_grants(login,purpose) where consumed is null and revoked is null;
create table account_reviews(
 hash text primary key, reviewer text not null, tenant text not null, role text not null
 check(role in ('clinic','pharmacy','ops')), deadline timestamptz not null);
create table account_help(
 id bigserial primary key, organisation text not null, login text not null,
 reason text not null check(reason in ('password','factor','delivery','notice')),
 created timestamptz not null default now(), resolved timestamptz);
create unique index open_help on account_help(organisation,login,reason) where resolved is null;
create table account_jobs(id bigserial primary key, identifier text not null, created timestamptz default now());
create table account_audit(id bigserial primary key, action text not null, subject_hash text not null,
 actor_hash text, created timestamptz not null default now());
create table account_limits(bucket text primary key, since timestamptz not null, hits int not null);
