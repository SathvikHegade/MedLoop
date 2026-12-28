create table delivery_qr (
  token uuid primary key,
  order_id int not null references orders,
  pharmacy text not null references staff(login),
  packs int not null check (packs between 1 and 2),
  amount_paise bigint not null check (amount_paise > 0),
  expires timestamptz not null,
  state text not null check (state in ('pending','paid','applied','closed','refunded'))
);
create unique index delivery_qr_one_active on delivery_qr(order_id)
  where state in ('pending','paid','applied');
create index delivery_qr_pharmacy on delivery_qr(pharmacy, order_id desc)
  where state='applied';

create table delivery_settlements (
  order_id int primary key references orders,
  pharmacy text not null references staff(login),
  collected_paise bigint not null check (collected_paise > 0),
  courier_paise bigint not null check (courier_paise >= 0),
  platform_paise bigint not null check (platform_paise >= 0),
  created timestamptz not null default now(),
  check (courier_paise + platform_paise <= collected_paise)
);
create trigger preserve_delivery_settlement before update or delete on delivery_settlements
  for each row execute function deny_rewrite();

create function close_delivery_qr() returns trigger language plpgsql as $$
begin
  if old.status='In transit' and new.status <> old.status then
    update delivery_qr set state=case when state='paid' then 'refunded' else 'closed' end
      where order_id=new.id and state in ('pending','paid');
  end if;
  return new;
end $$;
create trigger close_delivery_qr_after_transit after update of status on orders
  for each row execute function close_delivery_qr();
