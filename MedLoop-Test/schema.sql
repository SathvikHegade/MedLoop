CREATE TABLE IF NOT EXISTS staff(
 login text primary key, tenant text not null, role text not null check(role in ('clinic','pharmacy','ops')), password text not null);
CREATE TABLE IF NOT EXISTS patients(
 id serial primary key, tenant text not null, name text not null, language text not null, access_hash text unique not null,
 consent text default 'Pending' not null, version int default 0 not null, review text default 'Awaiting consent' not null,
 note text default '' not null, created timestamptz default now());
CREATE TABLE IF NOT EXISTS sessions(
 token text primary key, login text references staff, patient int references patients, expires timestamptz not null,
 check(num_nonnulls(login,patient)=1));
CREATE TABLE IF NOT EXISTS attempts(ip text primary key, since timestamptz not null, hits int not null);
CREATE TABLE IF NOT EXISTS documents(
 patient int references patients, version int, image bytea not null, extracted text not null, expires date, reviewer text references staff,
 primary key(patient,version));
CREATE TABLE IF NOT EXISTS stock(
 tenant text, sku text, qty int not null check(qty>=0), price int not null check(price>0), primary key(tenant,sku));
CREATE TABLE IF NOT EXISTS items(
 id serial primary key, patient int, version int, sku text not null, days int not null check(days>0), depletion date not null,
 status text not null default 'Scheduled', cycle int not null default 1, quoted int,
 foreign key(patient,version) references documents, unique(patient,version,sku));
CREATE TABLE IF NOT EXISTS orders(
 id serial primary key, item int references items, cycle int not null, amount int not null, status text default 'Reserved' not null,
 slot text default 'Morning' not null, batch text, expiry date, created timestamptz default now(), unique(item,cycle));
CREATE TABLE IF NOT EXISTS events(
 id bigserial primary key, patient int references patients, actor text not null, action text not null, created timestamptz default now());
CREATE TABLE IF NOT EXISTS outbox(
 id bigserial primary key, patient int references patients, body text not null, sent timestamptz, created timestamptz default now());
CREATE INDEX IF NOT EXISTS due ON items(status,depletion);
CREATE INDEX IF NOT EXISTS pending ON outbox(id) where sent is null;
CREATE INDEX IF NOT EXISTS by_tenant ON patients(tenant,id);
CREATE INDEX IF NOT EXISTS patient_events ON events(patient,id desc);
ALTER TABLE patients ADD COLUMN IF NOT EXISTS callback boolean default false;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS recalled boolean default false;
ALTER TABLE orders ADD COLUMN IF NOT EXISTS deadline timestamptz default now()+interval '24 hours';
ALTER TABLE items ADD COLUMN IF NOT EXISTS remind_after date;
