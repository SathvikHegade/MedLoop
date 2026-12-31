alter table financial_orders drop constraint financial_orders_method_check;
alter table financial_orders add constraint financial_orders_method_check
  check(method in ('online','qr','cod'));
