alter table financial_orders add column pharmacy_home text;
update financial_orders f set pharmacy_home=o.stock_tenant from orders o where o.id=f.order_id;
-- Preserve existing account and transfer history. Future settlements use the pharmacy organisation.
