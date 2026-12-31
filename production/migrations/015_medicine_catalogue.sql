create table medicine_catalogue (
  tenant text not null,
  sku text not null,
  name text not null check(length(name) between 2 and 140),
  pack_size int not null check(pack_size between 1 and 10000),
  unit text not null check(length(unit) between 1 and 40),
  active boolean not null default true,
  revision int not null default 1,
  changed_by text not null references staff(login),
  updated timestamptz not null default now(),
  primary key(tenant,sku),
  foreign key(tenant,sku) references stock
);
