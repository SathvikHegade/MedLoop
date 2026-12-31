-- Legal verification is deferred. Preserve historical documents without requiring new uploads.
alter table organisations drop constraint if exists organisations_check;
drop index pharmacy_registration;
drop index registration_ci;
create unique index pharmacy_registration on organisations(lower(licence))
  where kind='pharmacy' and length(licence)>0;
create unique index registration_ci on organisations(lower(registration)) where length(registration)>0;
alter table organisations add column mobile text not null default '',
  add column service_location text not null default '',
  add column contact_verified boolean not null default false,
  add column legal_status text not null default 'deferred'
    check(legal_status in ('deferred','unverified','verified'));

create table organisation_owners (
  organisation text primary key references organisations(name),
  login text not null unique,
  password_hash text not null,
  challenge_hash text unique,
  expires timestamptz,
  verified timestamptz,
  factor_hashes text[],
  activated timestamptz
);
create unique index pending_owner_login on organisation_owners(lower(login));
