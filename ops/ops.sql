create schema if not exists ops;

create table if not exists ops.loads (
  file_sha256 text primary key,
  source_file text,
  row_count int,
  loaded_at timestamptz default now()
);

alter table ops.loads add column if not exists rows_new int;

create table if not exists ops.checks (
  run_at timestamptz,
  stage text,
  name text,
  severity text,
  violations bigint
);

create or replace function ops.nul(t text) returns text
language sql stable as $$
  select case
    when lower(trim(t)) in
      ('', 'null', 'n/a', 'tbd', 'unknown', '???', 'error') then null
    else trim(t) end
$$;

create or replace function ops.ts(t text) returns timestamp
language sql stable as $$
  select case
    when t ~ '^\d{4}-\d\d-\d\d([T ]\d\d:\d\d:\d\d)?$' then t::timestamp
    when t ~ '^\d{10}$'
      then timestamp 'epoch' + t::bigint * interval '1 second'
    when t ~ '^\d\d/\d\d/\d{4}$'
      then to_timestamp(t, 'MM/DD/YYYY')::timestamp
    when t ~ '^\d\d/\d\d/\d{4} \d\d:\d\d [AP]M$'
      then to_timestamp(t, 'MM/DD/YYYY HH12:MI AM')::timestamp
    when t ~ '^\d\d-\d\d-\d{4} \d\d:\d\d:\d\d$'
      then to_timestamp(t, 'MM-DD-YYYY HH24:MI:SS')::timestamp
    when t ~ '^\d\d-[A-Z][a-z]{2}-\d{4} \d\d:\d\d$'
      then to_timestamp(t, 'DD-Mon-YYYY HH24:MI')::timestamp
  end
$$;
