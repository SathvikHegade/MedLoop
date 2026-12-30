-- Account identity stays in its home organisation; care access needs an explicit membership.
create table care_memberships(
  tenant text not null, login text not null references staff(login),
  role text not null, active boolean not null default true, granted_by text not null,
  primary key(tenant,login,role)
);
insert into care_memberships(tenant,login,role,granted_by)
 select tenant,login,role,'migration' from staff;
create function maintain_home_membership() returns trigger language plpgsql as $$
begin
  insert into care_memberships(tenant,login,role,granted_by)
  values(new.tenant,new.login,new.role,'account') on conflict do nothing;
  return new;
end $$;
create trigger staff_home_membership after insert or update of tenant,role on staff
  for each row execute function maintain_home_membership();
do $$ declare constraint_row record;
begin
  for constraint_row in select conrelid::regclass as table_name,conname from pg_constraint
    where contype='f' and confrelid='staff'::regclass
      and conrelid in ('assignments'::regclass,'delivery_partners'::regclass)
  loop
    execute format('alter table %s drop constraint %I',constraint_row.table_name,constraint_row.conname);
  end loop;
end $$;
alter table assignments add foreign key(tenant,login,role) references care_memberships;
alter table delivery_partners
  add foreign key(tenant,pharmacy,pharmacy_role) references care_memberships,
  add foreign key(tenant,desk,desk_role) references care_memberships;
alter table sessions add column context_tenant text;
alter table orders add column stock_tenant text;
update orders o set stock_tenant=p.tenant from items i join patients p on p.id=i.patient where o.item=i.id;

create table partnership_requests(
  id bigserial primary key,
  clinic text not null references organisations(name),
  partner text not null references organisations(name),
  requested_by text not null references staff(login),
  state text not null default 'pending' check(state in ('pending','active','rejected','revoked')),
  pharmacy text references staff(login),desk text references staff(login),
  decided_by text references staff(login),
  created timestamptz not null default now()
);
create unique index pending_partnership_request on partnership_requests(clinic,partner) where state='pending';
