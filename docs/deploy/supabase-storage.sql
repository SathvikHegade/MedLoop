-- Execute only against the separately approved medloop-staging project.
-- No public policies or browser credentials are created.
do $$
begin
 if exists(select 1 from storage.buckets where id='medloop-prescriptions' and public) then
  raise exception 'The MedLoop archive bucket must be private';
 end if;
end $$;
insert into storage.buckets(id,name,public,file_size_limit)
values('medloop-prescriptions','medloop-prescriptions',false,33554432)
on conflict(id) do nothing;
