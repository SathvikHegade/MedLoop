alter table payment_intents add column payment_ref text unique;
alter table payment_events add column entity text;
create unique index one_provider_event on payment_events(provider,entity,kind) where entity is not null;
alter table outbox add column template text;
create index assisted_notices on outbox(patient,contact_version,channel) where template is not null;
create view settlement_exceptions as
 select p.tenant,o.id,m.state from payment_intents m join orders o on o.id=m.order_id
 join items i on i.id=o.item join patients p on p.id=i.patient
 where m.amount_paise<>o.amount::bigint*100 or m.state='failed' or
 (o.delivered>0 and (m.collected-m.refunded)*o.quantity<>m.amount_paise*o.delivered) or
 (o.status in ('Cancelled','Expired','Quarantined') and o.delivered=0 and m.collected>m.refunded);
