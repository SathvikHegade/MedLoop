create table finance_rules (
  tenant text primary key,
  delivery_paise bigint not null default 0 check(delivery_paise between 0 and 10000000),
  platform_paise bigint not null default 0 check(platform_paise between 0 and 10000000),
  funding_limit_paise bigint not null default 0 check(funding_limit_paise between 0 and 100000000),
  opening_paise bigint not null default 0 check(opening_paise between 0 and funding_limit_paise),
  revision int not null default 1,
  changed_by text not null references staff(login)
);
create table virtual_accounts (
  id text primary key,
  kind text not null check(kind in ('patient','pharmacy','delivery','platform','escrow','issuance')),
  owner text not null,
  balance_paise bigint not null default 0,
  check(balance_paise>=0 or kind='issuance')
);
create table virtual_transfers (
  id uuid primary key,
  idempotency text not null unique,
  source text not null references virtual_accounts,
  destination text not null references virtual_accounts,
  amount_paise bigint not null check(amount_paise>0),
  kind text not null,
  order_id int references orders,
  actor text not null,
  reversal_of uuid references virtual_transfers,
  created timestamptz not null default clock_timestamp(),
  check(source<>destination)
);
create trigger preserve_virtual_transfers before update or delete on virtual_transfers
  for each row execute function deny_rewrite();
create index virtual_transfer_source on virtual_transfers(source,created desc);
create index virtual_transfer_destination on virtual_transfers(destination,created desc);
create table financial_orders (
  order_id int primary key references orders,
  patient int not null references patients,
  pharmacy text not null references staff(login),
  delivery text not null references staff(login),
  medicine_paise bigint not null check(medicine_paise>0),
  delivery_paise bigint not null check(delivery_paise>=0),
  platform_paise bigint not null check(platform_paise>=0),
  packs int not null check(packs between 1 and 2),
  method text not null default 'online' check(method in ('online','cod')),
  paid_paise bigint not null default 0,
  settled_paise bigint not null default 0,
  refunded_paise bigint not null default 0,
  state text not null default 'unpaid' check(state in ('unpaid','paid','settled','partial','refunded','cancelled')),
  check(paid_paise between 0 and medicine_paise+delivery_paise+platform_paise),
  check(settled_paise>=0 and refunded_paise>=0 and settled_paise+refunded_paise<=paid_paise)
);
create table app_notifications (
  id bigserial primary key,
  recipient text not null,
  event_key text not null,
  title text not null,
  order_id int references orders,
  transfer_id uuid references virtual_transfers,
  created timestamptz not null default clock_timestamp(),
  read_at timestamptz,
  unique(recipient,event_key)
);
create index app_notifications_recipient on app_notifications(recipient,id desc);
