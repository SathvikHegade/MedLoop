-- Approved delivery-provider activation. The verified destination is never returned by an API.
alter table delivery_contacts add column destination text;
alter table delivery_contacts add constraint contact_destination_format
  check(destination is null or destination ~ '^\+[1-9][0-9]{7,14}$');
create table message_callbacks (
  provider text not null,
  event_key text not null,
  message_id text not null,
  state text not null,
  received timestamptz not null default clock_timestamp(),
  primary key(provider, event_key)
);
create index message_callbacks_message on message_callbacks(provider, message_id);
