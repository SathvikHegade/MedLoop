create table delivery_pickups (
  order_id int primary key references delivery_acceptances(order_id),
  picked_up_at timestamptz not null default clock_timestamp()
);
create trigger preserve_delivery_pickups before update or delete on delivery_pickups
  for each row execute function deny_rewrite();
