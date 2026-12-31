create table account_mail_delivery(
 id text primary key,
 state text not null check(state in ('unknown','accepted','failed')),
 updated timestamptz not null default now()
);
