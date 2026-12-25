-- No implicit delivery opt-in, operator privilege or real transport.
create table delivery_partners (
 tenant text not null, pharmacy text not null, desk text not null,
 pharmacy_role text generated always as ('pharmacy'::text) stored,
 desk_role text generated always as ('ops'::text) stored,
 active boolean not null default false,
 primary key(tenant,pharmacy,desk),
 foreign key(tenant,pharmacy,pharmacy_role) references staff(tenant,login,role),
 foreign key(tenant,desk,desk_role) references staff(tenant,login,role)
);
create view delivery_scope as
 select a.tenant,a.patient,a.login clinic,b.login pharmacy,d.login desk
 from assignments a join assignments b using(tenant,patient)
 join assignments d using(tenant,patient)
 join delivery_partners q on q.tenant=a.tenant and q.pharmacy=b.login and q.desk=d.login and q.active
 join staff sa on sa.login=a.login and sa.enabled
 join staff sb on sb.login=b.login and sb.enabled
 join staff sd on sd.login=d.login and sd.enabled
 where a.role='clinic' and b.role='pharmacy' and d.role='ops';
create table delivery_contacts (
 tenant text not null, patient int primary key, version int not null, revision int not null default 1,
 route text not null, suffix text not null, language text not null check(language in ('English','Kannada')),
 sms_at timestamptz, whatsapp_at timestamptz, sms boolean not null default false, whatsapp boolean not null default false,
 challenge text, channel text, deadline timestamptz, attempts int not null default 0,
 check(not sms or sms_at is not null),check(not whatsapp or whatsapp_at is not null),
 foreign key(tenant,patient) references patients(tenant,id)
);
create index contact_route on delivery_contacts(tenant,route);
create table delivery_choices (
 id bigserial primary key,tenant text not null, patient int not null, version int not null,
 channel text not null check(channel in ('sms','whatsapp')), allowed boolean not null,
 purpose text not null default 'parcel status', actor text not null, reason text not null,
 language text not null, recorded timestamptz not null default clock_timestamp(),
 foreign key(tenant,patient) references patients(tenant,id)
);
create table delivery_limits(bucket text primary key, since timestamptz not null, hits int not null);
create table parcels (
 ref text primary key default ('ML-'||upper(left(replace(gen_random_uuid()::text,'-',''),12))),
 tenant text not null, patient int not null, order_id int not null references orders,
 parent text references parcels, units int not null, state text not null,
 latest bigint, last_sequence bigint not null default 0, last_event timestamptz,
 area text, seen timestamptz, eta timestamptz, observed_by text,
 delayed boolean not null default false, unique(tenant,patient,ref),
 foreign key(tenant,patient) references patients(tenant,id)
);
create unique index one_main_parcel on parcels(order_id) where parent is null;
create unique index one_remainder on parcels(parent) where parent is not null;
insert into parcels(tenant,patient,order_id,units,state)
 select p.tenant,p.id,o.id,o.quantity,o.status from orders o join items i on o.item=i.id join patients p on i.patient=p.id
 where o.status in ('Packed','In transit','Failed','Delivered','On hold');
create table parcel_events(
 id bigserial primary key,tenant text not null,patient int not null,ref text not null,
 event_key text not null,source text not null,kind text not null, sequence bigint,
 occurred timestamptz not null,received timestamptz not null default clock_timestamp(),
 area text,seen timestamptz,eta timestamptz,coalesced boolean not null,
 clinic text not null,pharmacy text not null,desk text not null,
 foreign key(tenant,patient,ref) references parcels(tenant,patient,ref),
 unique(tenant,ref,source,event_key),unique(tenant,patient,ref,id)
);
alter table parcels add foreign key(latest) references parcel_events;
alter table outbox add column parcel_event bigint, add column parcel_ref text, add column tenant text,add column receipt_time timestamptz,
 add column channel text check(channel in ('sms','whatsapp')),add column contact_version int,
 add constraint delivery_payload check(parcel_event is null or (body='' and channel is not null and contact_version is not null and parcel_ref is not null and tenant is not null)),
 add foreign key(tenant,patient,parcel_ref,parcel_event) references parcel_events(tenant,patient,ref,id),
 add unique(tenant,parcel_ref,parcel_event,channel);
create index parcel_pending on outbox(patient,parcel_ref,state) where parcel_event is not null;
create table delivery_review(
 ref text references parcels,channel text not null,issue text not null,created timestamptz default now(),
 primary key(ref,channel));
create table delivery_callbacks(
 tenant text not null, provider text not null, event_key text not null,
 received timestamptz default clock_timestamp(),primary key(tenant,provider,event_key));
-- Private simulated provider store. No browser read route or live subscriber data.
create table parcel_inbox (
 job bigint primary key references outbox,route text not null,channel text not null,
 message_id text unique not null, content text not null,segments int not null,
 accepted timestamptz not null default clock_timestamp());
