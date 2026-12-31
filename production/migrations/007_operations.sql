-- Preserve the RC3 ledgers. Registration does not imply authorisation.
alter table staff drop constraint staff_role_check;
alter table staff add constraint staff_role_check check(role in ('clinic','ops','pharmacy','org_admin','platform'));
alter table staff add column offboarded boolean not null default false, add check(not offboarded or not enabled);
create table organisations(
 name text primary key, kind text not null check(kind in ('hospital','clinic','pharmacy')),
 contact text not null,address text not null,representative text not null, registration text not null,
 licence text not null, proof bytea not null, proof_hash text not null,
 state text not null default 'pending' check(state in ('pending','review','approved','rejected','suspended','revoked')),
 revision integer not null default 1,reviewed_by text references staff,updated timestamptz not null default now(),
 check(kind!='pharmacy' or length(licence)>0)
);
create unique index org_name_ci on organisations(lower(name));
create unique index pharmacy_registration on organisations(lower(licence)) where kind='pharmacy';
create unique index registration_ci on organisations(lower(registration));
create table governance(
 id bigserial primary key, tenant text not null,actor text not null,action text not null,
 subject_hash text not null,recorded timestamptz not null default clock_timestamp()
);
create index governance_by_org on governance(tenant,id desc);
create table partnerships(
 tenant text not null,pharmacy text not null,desk text not null,
 partner text not null references organisations(name),approved_by text not null references staff,
 changed timestamptz not null default now(),primary key(tenant,pharmacy,desk),
 foreign key(tenant,pharmacy,desk) references delivery_partners
);
create table reconciliation_tasks(
 tenant text not null,order_id int primary key references orders,reason text not null,
 created timestamptz default now(),resolved timestamptz,resolved_by text references staff
);
create table record_keys(
 tenant text not null,record_hash text not null,patient int not null,
 primary key(tenant,record_hash),foreign key(tenant,patient) references patients(tenant,id)
);
create table phone_actions(
 id uuid primary key,tenant text not null,patient int not null,actor text not null references staff,
 action text not null,evidence text not null,fingerprint text not null,recorded timestamptz not null default now(),
 foreign key(tenant,patient) references patients(tenant,id)
);
create table stock_lots(
 tenant text not null,sku text not null,batch text not null,expiry date not null,available int not null check(available>=0),
 primary key(tenant,sku,batch),foreign key(tenant,sku) references stock
);
create table lot_journal(
 id uuid primary key,tenant text not null,sku text not null,batch text not null,delta int not null,
 actor text not null,reason text not null,fingerprint text not null,recorded timestamptz not null default now(),
 foreign key(tenant,sku,batch) references stock_lots
);
create table stock_thresholds(tenant text not null,sku text not null,minimum int not null check(minimum>=0),
 primary key(tenant,sku),foreign key(tenant,sku) references stock);
create table lot_reservations(order_id integer primary key references orders,tenant text not null,sku text not null,batch text not null,
 units int not null check(units>0),released boolean not null default false,foreign key(tenant,sku,batch) references stock_lots);
create table shipment_assignments(
 ref text primary key references parcels,carrier text not null,external_ref text not null,assigned_by text not null references staff,
 assigned timestamptz default now(),unique(carrier,external_ref)
);
create table order_history(
 id bigserial primary key,order_id integer not null references orders,state text not null,delivered int not null,
 recorded timestamptz not null default clock_timestamp()
);
insert into order_history(order_id,state,delivered) select id,status,delivered from orders;
create function record_order_change() returns trigger language plpgsql as $$
begin
 if TG_OP='INSERT' or (new.status,new.delivered) is distinct from (old.status,old.delivered) then
 insert into order_history(order_id,state,delivered) values (new.id,new.status,new.delivered);
 end if;
 return new;
end $$;
create trigger record_transition after insert or update on orders for each row execute function record_order_change();
create index order_versions on order_history(order_id,id);
create table payment_intents(
 order_id int primary key references orders,provider text not null,external_id text unique,
 amount_paise bigint not null check(amount_paise>0),collected bigint not null default 0,refunded bigint not null default 0,
 state text not null check(state in ('pending','failed','collected','partial_refund','refunded','cancelled')),
 check(collected between 0 and amount_paise and refunded between 0 and collected)
);
create table payment_events(
 provider text not null,event_id text not null,order_id int not null references payment_intents,
 kind text not null,amount_paise bigint not null check(amount_paise>=0),recorded timestamptz not null default now(),
 primary key(provider,event_id)
);
create function deny_rewrite() returns trigger language plpgsql as $$
begin raise exception 'Append-only ledger'; end $$;
create trigger preserve_history before delete or update on order_history for each row execute function deny_rewrite();
create trigger preserve_governance before delete or update on governance for each row execute function deny_rewrite();
create trigger preserve_payment_events before delete or update on payment_events for each row execute function deny_rewrite();
create trigger preserve_lots before delete or update on lot_journal for each row execute function deny_rewrite();
create trigger preserve_calls before update or delete on phone_actions for each row execute function deny_rewrite();
create table restore_checks(verified timestamptz not null,manifest text not null);
create index patient_search on patients(tenant,lower(name),id);
create index staff_tenant_role on staff(tenant,role,login) where enabled;
create index delivery_jobs on outbox(tenant,state,due_at) where parcel_event is not null;
create index parcel_scope on parcels(tenant,patient,order_id);
create index items_order_history on orders(item,id desc);
create index due_accounts on account_jobs(created,id);
create index pending_reviews on staff_requests(organisation,state,id);
create index assignment_partners on assignments(tenant,login,patient);
create index pending_reconciliation on reconciliation_tasks(tenant,order_id) where resolved is null;
create index parcel_events_delivery on outbox(parcel_event,channel) where parcel_event is not null;
