create table delivery_acceptances (
  order_id int primary key references orders,
  tenant text not null,
  desk text not null references staff(login),
  accepted_at timestamptz not null default clock_timestamp()
);
create trigger preserve_delivery_acceptances before update or delete on delivery_acceptances
  for each row execute function deny_rewrite();
