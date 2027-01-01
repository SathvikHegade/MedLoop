create table image_grants(
 token text references sessions(token) on delete cascade,
 patient int references patients, valid_until timestamptz not null,primary key(token,patient));
create index by_patient_outbox on outbox(patient,id desc);
create index worker_scan on patients(scanned_at nulls first,id) where consent='Active' and review='Verified';
