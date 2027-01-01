alter table items add column quantity int not null default 1 check(quantity between 1 and 2),
 add column window_name text not null default 'Morning';
alter table orders add column quantity int not null default 1 check(quantity between 1 and 2),
 add column delivered int not null default 0 check(delivered>=0 and delivered<=quantity),
 add column reason text,add column owner text,add column next_step text,
 add column proposal text,add column proposed_slot text,add column propose_until timestamptz;
update orders set delivered=1 where status='Delivered';
update orders set reason='Legacy exception',owner='Pharmacy',next_step='Reconcile released goods' where status in ('On hold','Failed');
create table windows(tenant text,slot text check(slot in ('Morning','Evening')),available boolean not null default true, primary key(tenant,slot));
create table movements(id bigserial primary key,tenant text,sku text,order_id int references orders,
 kind text not null,delta int not null, created timestamptz default now(),
 foreign key(tenant,sku) references stock, unique(order_id,kind));
create table receipts(order_id int primary key references orders,collected int not null check(collected>0),created timestamptz default now());
alter table outbox add column state text not null default 'queued',add column attempts int not null default 0,
 add column due_at timestamptz default now(),add column lease_until timestamptz,
 add column provider_id text unique,add column lease text,add column error_code text;
update outbox set state='simulated' where sent is not null;
create index delivery_queue on outbox(state,due_at);
create table inbound(id text primary key,received timestamptz default now());
create table simulated_inbox(event_id bigint primary key references outbox,accepted_at timestamptz default now());
