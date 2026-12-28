alter table organisations add column service_areas jsonb not null default '[]'::jsonb
  check(jsonb_typeof(service_areas)='array');
update organisations set service_areas=jsonb_build_array(service_location)
 where length(service_location)>=2;
