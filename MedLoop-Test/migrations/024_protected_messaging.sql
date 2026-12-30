-- Keep the draft plaintext column empty, including for upgraded installations.
alter table delivery_contacts add constraint prohibit_raw_destination check(destination is null);
alter table delivery_contacts add column sealed_destination bytea;
alter table outbox add column submission_ref text unique;
create trigger preserve_message_callbacks before update or delete on message_callbacks
  for each row execute function deny_rewrite();
