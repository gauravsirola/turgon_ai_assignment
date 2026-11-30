create schema if not exists meta;

create table if not exists meta.runs (
  run_id bigint generated always as identity primary key,
  started_at timestamptz default now(),
  finished_at timestamptz,
  status text default 'running',
  input_file text,
  input_sha256 text,
  rows_new int,
  rows_bronze int,
  rows_quarantine int,
  rows_silver int,
  rows_fact int,
  rule_hashes jsonb
);

create table if not exists meta.lineage (
  lineage_id bigint generated always as identity primary key,
  run_id bigint references meta.runs,
  step text,
  source text,
  target text,
  transform text,
  transform_sha256 text,
  rows_in bigint,
  rows_out bigint,
  note text,
  started_at timestamptz,
  finished_at timestamptz default now()
);

create table if not exists meta.loads (
  file_sha256 text primary key,
  source_file text,
  row_count int,
  rows_new int,
  run_id bigint references meta.runs,
  loaded_at timestamptz default now()
);

create table if not exists meta.checks (
  run_id bigint references meta.runs,
  run_at timestamptz,
  stage text,
  name text,
  severity text,
  violations bigint
);

create or replace function meta.nul(t text) returns text
language sql stable as $$
  select case
    when lower(trim(t)) in
      ('', 'null', 'n/a', 'tbd', 'unknown', '???', 'error') then null
    else trim(t) end
$$;

create or replace function meta.ts(t text) returns timestamp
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
